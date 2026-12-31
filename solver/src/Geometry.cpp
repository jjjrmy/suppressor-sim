#include "Solver.H"
#include "Wall.H"
#include <AMReX_MultiFabUtil.H>
#include <cmath>

using namespace amrex;

// Named, because CUDA kernels can't capture types from an unnamed namespace.
namespace cutcell {
// The bullet's axial span over each sub-column near the axis.
struct SpanTable {
    GpuArray<double, 2> const* data;
    int n, i0, j0, ns;
    AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
    GpuArray<double, 2> const& operator() (int i, int j, int sx, int sy) const noexcept {
        return data[std::size_t((j - j0) * ns + sy) * n + std::size_t((i - i0) * ns + sx)];
    }
};

// Keep only the largest connected pocket, so a wall thinner than a cell still separates its two sides.
AMREX_GPU_HOST_DEVICE inline
void keep_largest (std::uint64_t* w) noexcept
{
    std::uint64_t rest[8], best[8] = {};
    int nbest = 0;
    for (int z = 0; z < 8; ++z) { rest[z] = w[z]; }
    for (int z0 = 0; z0 < 8; ++z0) {
        while (rest[z0]) {
            std::uint64_t c[8] = {};
            c[z0] = rest[z0] & (~rest[z0] + 1);
            for (bool grew = true; grew;) {
                grew = false;
                for (int z = 0; z < 8; ++z) {
                    std::uint64_t g = c[z] | ((c[z] & ~COL7) << 1) | ((c[z] & ~COL0) >> 1) | (c[z] << 8) | (c[z] >> 8);
                    if (z > 0) { g |= c[z-1]; }
                    if (z < 7) { g |= c[z+1]; }
                    g &= rest[z];
                    if (g != c[z]) { c[z] = g; grew = true; }
                }
            }
            int n = 0;
            for (int z = 0; z < 8; ++z) { n += popcount(c[z]); rest[z] &= ~c[z]; }
            if (n > nbest) { nbest = n; for (int z = 0; z < 8; ++z) { best[z] = c[z]; } }
        }
    }
    for (int z = 0; z < 8; ++z) { w[z] = best[z]; }
}

AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
double overlap (double a0, double a1, double b0, double b1) noexcept { return amrex::max(0.0, amrex::min(a1, b1) - amrex::max(a0, b0)); }

AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
double clean (double v) noexcept { return v < 1e-10 ? 0.0 : v; }
}
using namespace cutcell;

void Solver::build_masks ()
{
    for (int lev = 0; lev <= finest_level; ++lev) {
        auto& L = m_lev[lev];
        L.mask.setVal(0);
        L.mask.setVal(1, 0, 1, 0);
        if (lev < finest_level) {
            const BoxArray fine = amrex::coarsen(boxArray(lev + 1), refRatio(lev));
            for (MFIter mfi(L.mask); mfi.isValid(); ++mfi) {
                for (auto const& is : fine.intersections(mfi.validbox())) {
                    L.mask[mfi].setVal<RunOn::Device>(0, is.second);
                }
            }
        }
        L.mask.FillBoundary(geom[lev].periodicity());
        for (MFIter mfi(L.mask); mfi.isValid(); ++mfi) { L.active[mfi] = L.mask[mfi].max<RunOn::Device>(mfi.validbox()) > 0; }
    }
}

void Solver::measure_static (int lev, int box, Box const& cells)
{
    auto& L = m_lev[lev];
    auto const& b = (*L.bits)[box].const_array();
    auto const& v0 = L.V0[box].array();
    auto const& v1 = L.V1[box].array();
    ParallelFor(cells & L.V0[box].box(), [=] AMREX_GPU_DEVICE (int i, int j, int k) {
        int n = 0;
        for (int z = 0; z < NS; ++z) { n += popcount(b(i,j,k,z)); }
        v0(i,j,k) = v1(i,j,k) = n / Real(512);
    });
    auto const& ax = L.ap[0][box].array();
    auto const& ay = L.ap[1][box].array();
    auto const& az = L.ap[2][box].array();
    // Outermost faces of the ghosted box have no neighbour to compare with.
    auto inner = [&] (int d) {
        return amrex::surroundingNodes(cells, d).growLo(d, -1).growHi(d, -1) & L.ap[d][box].box();
    };
    ParallelFor(inner(0), [=] AMREX_GPU_DEVICE (int i, int j, int k) {
        int n = 0;
        for (int z = 0; z < NS; ++z) { n += popcount((b(i-1,j,k,z) >> 7) & b(i,j,k,z) & COL0); }
        ax(i,j,k) = n / Real(64);
    });
    ParallelFor(inner(1), [=] AMREX_GPU_DEVICE (int i, int j, int k) {
        int n = 0;
        for (int z = 0; z < NS; ++z) { n += popcount((b(i,j-1,k,z) >> 56) & b(i,j,k,z) & 0xffULL); }
        ay(i,j,k) = n / Real(64);
    });
    ParallelFor(inner(2), [=] AMREX_GPU_DEVICE (int i, int j, int k) {
        az(i,j,k) = popcount(b(i,j,k-1,7) & b(i,j,k,0)) / Real(64);
    });
}

void Solver::build_static_geometry (int lev)
{
    auto& L = m_lev[lev];
    auto const dx = geom[lev].CellSizeArray();
    auto const plo = geom[lev].ProbLoArray();
    const Solid::View solid = m_solid.view();
    L.bits = std::make_unique<FabArray<BitFab>>(L.U.boxArray(), L.U.DistributionMap(), NS, 4);
#ifdef AMREX_USE_OMP
#pragma omp parallel if (Gpu::notInLaunchRegion())
#endif
    for (MFIter mfi(L.U, MFItInfo().SetDynamic(true)); mfi.isValid(); ++mfi) {
        auto& fab = (*L.bits)[mfi];
        fab.setVal<RunOn::Device>(~std::uint64_t(0));
        auto const& b = fab.array();
        const Box bx = fab.box();
        if (!m_solid.empty()) {
            const auto lo = amrex::lbound(bx), hi = amrex::ubound(bx);
            const Box base(IntVect(lo.x, lo.y, 0), IntVect(hi.x, hi.y, 0));
            IArrayBox counts(base, 2 * std::max(solid.nmesh, 1));
            Elixir hold = counts.elixir();
            auto const& c = counts.array();
            const bool sort = m_rec.on;
            auto const who = sort ? L.who[mfi].array() : Array4<int>{};
            const Box named = sort ? L.who[mfi].box() : Box();
            ParallelFor(base, [=] AMREX_GPU_DEVICE (int i, int j, int) {
                for (int m = 0; m < 2 * solid.nmesh; ++m) { c(i,j,0,m) = 0; }
                Solid::Spans iv;
                for (int sy = 0; sy < NS; ++sy) {
                for (int sx = 0; sx < NS; ++sx) {
                    int asked, bad;
                    solid.column(plo[0] + (i + (sx + Real(0.5)) / NS) * dx[0], plo[1] + (j + (sy + Real(0.5)) / NS) * dx[1], iv, asked, bad);
                    for (int m = 0; m < solid.nmesh; ++m) {
                        c(i,j,0,2*m) += (asked >> m) & 1;
                        c(i,j,0,2*m+1) += (bad >> m) & 1;
                    }
                    const std::uint64_t bit = std::uint64_t(1) << (sx + NS * sy);
                    for (int s = 0; s < iv.n; ++s) {
                        const Real h = dx[2] / NS;
                        // Clamped before the cast, because a solid may reach far outside the box.
                        const Real zlo = Real(lo.z) * NS, zhi = Real(hi.z + 1) * NS;
                        const long a = long(amrex::max(std::ceil((iv.z0[s] - plo[2]) / h - Real(0.5)), zlo));
                        const long e = long(amrex::min(std::ceil((iv.z1[s] - plo[2]) / h - Real(0.5)), zhi));
                        for (long q = a; q < e; ++q) {
                            const long k = q >= 0 ? q / NS : -((-q + NS - 1) / NS);
                            b(i, j, int(k), int(q - k * NS)) &= ~bit;
                            if (sort && named.contains(IntVect(i, j, int(k)))) { who(i,j,int(k)) += iv.part[s] ? -1 : 1; }
                        }
                    }
                }}
            });
            for (int m = 0; m < solid.nmesh; ++m) {
                const long asked = counts.sum<RunOn::Device>(base, 2 * m), bad = counts.sum<RunOn::Device>(base, 2 * m + 1);
#ifdef AMREX_USE_OMP
#pragma omp critical (solid_count)
#endif
                m_solid.count(m, asked, bad);
            }
            ParallelFor(bx, [=] AMREX_GPU_DEVICE (int i, int j, int k) {
                std::uint64_t w[8];
                bool all = true, none = true;
                for (int z = 0; z < NS; ++z) { w[z] = b(i,j,k,z); all = all && !~w[z]; none = none && !w[z]; }
                if (all || none) { return; }
                keep_largest(w);
                for (int z = 0; z < NS; ++z) { b(i,j,k,z) = w[z]; }
            });
        }
        measure_static(lev, mfi.index(), bx);
        const Real vmin = L.V0[mfi].min<RunOn::Device>(bx);
        L.cut[mfi] = vmin < 1;
    }
    if (m_bullet.active) {
        // Radius-to-axial-span table for every sub-column the bullet can touch.
        const int half = (int(std::ceil(m_bullet.r_max / std::min(dx[0], dx[1]))) + 5);
        L.span_half = half;
        const int n = 2 * half * NS;
        Gpu::HostVector<GpuArray<double, 2>> table(std::size_t(n) * n);
        const int ic = int(std::lround(-plo[0] / dx[0])), jc = int(std::lround(-plo[1] / dx[1]));
        for (int q = 0; q < n; ++q) {
            for (int p = 0; p < n; ++p) {
                const double x = plo[0] + (ic - half + (p + 0.5) / NS) * dx[0];
                const double y = plo[1] + (jc - half + (q + 0.5) / NS) * dx[1];
                double s0, s1;
                if (!m_bullet.span(std::hypot(x, y), s0, s1)) { s0 = 1e20; s1 = -1e20; }
                table[std::size_t(q) * n + p] = {s0, s1};
            }
        }
        L.span.resize(table.size());
        Gpu::copy(Gpu::hostToDevice, table.begin(), table.end(), L.span.begin());
    } else {
        L.bits.reset();
    }
}

Box Solver::tube_box (int lev, double t0, double t1) const
{
    auto const dx = geom[lev].CellSizeArray();
    auto const plo = geom[lev].ProbLoArray();
    const int half = m_lev[lev].span_half - 1;
    const int ic = int(std::lround(-plo[0] / dx[0])), jc = int(std::lround(-plo[1] / dx[1]));
    // Four spare cells on each side reset the cells the bullet has just left.
    const int k0 = int(std::floor((m_bullet.base(t0) - plo[2]) / dx[2])) - 4;
    const int k1 = int(std::floor((m_bullet.base(t1) + m_bullet.length - plo[2]) / dx[2])) + 4;
    return {IntVect(ic - half, jc - half, k0), IntVect(ic + half - 1, jc + half - 1, k1)};
}

void Solver::move_geometry (int lev, double t0, double t1)
{
    auto& L = m_lev[lev];
    auto const dx = geom[lev].CellSizeArray();
    auto const plo = geom[lev].ProbLoArray();
    const Box tube = tube_box(lev, t0, t1);
    const int n = 2 * L.span_half * NS;
    const int i0 = int(std::lround(-plo[0] / dx[0])) - L.span_half, j0 = int(std::lround(-plo[1] / dx[1])) - L.span_half;
    const double z0 = m_bullet.base(t0), z1 = m_bullet.base(t1), zm = 0.5 * (z0 + z1), h = dx[2] / NS;
    const SpanTable sub{L.span.data(), n, i0, j0, NS};

#ifdef AMREX_USE_OMP
#pragma omp parallel if (Gpu::notInLaunchRegion())
#endif
    for (MFIter mfi(L.U, MFItInfo().SetDynamic(true)); mfi.isValid(); ++mfi) {
        const int box = mfi.index();
        const Box cells = tube & L.V0[mfi].box();
        if (cells.isEmpty()) { continue; }
        L.cut[mfi] = 1;
        measure_static(lev, box, cells);
        auto const& b = (*L.bits)[mfi].const_array();
        auto const& v0 = L.V0[mfi].array();
        auto const& v1 = L.V1[mfi].array();
        in_double(cells, [=] AMREX_GPU_DEVICE (int i, int j, int k) {
            const double zc = plo[2] + k * dx[2], zt = zc + dx[2];
            double c0 = 0, c1 = 0;
            std::uint64_t full0 = 0, full1 = 0;
            for (int sy = 0; sy < NS; ++sy) {
            for (int sx = 0; sx < NS; ++sx) {
                auto const& s = sub(i, j, sx, sy);
                if (s[1] < s[0] || z1 + s[1] <= zc || z0 + s[0] >= zt) { continue; }
                const int col = sx + NS * sy;
                const std::uint64_t bit = std::uint64_t(1) << col;
                const bool f0 = z0 + s[0] <= zc && z0 + s[1] >= zt, f1 = z1 + s[0] <= zc && z1 + s[1] >= zt;
                if (f0) { full0 |= bit; }
                if (f1) { full1 |= bit; }
                if (f0 && f1) { continue; }
                for (int z = 0; z < NS; ++z) {
                    if ((b(i,j,k,z) >> col) & 1) {
                        if (!f0) { c0 += overlap(z0 + s[0], z0 + s[1], zc + z * h, zc + (z + 1) * h); }
                        if (!f1) { c1 += overlap(z1 + s[0], z1 + s[1], zc + z * h, zc + (z + 1) * h); }
                    }
                }
            }}
            if (full0 | full1) {
                for (int z = 0; z < NS; ++z) {
                    c0 += popcount(b(i,j,k,z) & full0) * h;
                    c1 += popcount(b(i,j,k,z) & full1) * h;
                }
            }
            const double f = 1.0 / (h * 512);
            v0(i,j,k) = clean(v0(i,j,k) - c0 * f);
            v1(i,j,k) = clean(v1(i,j,k) - c1 * f);
        });

        // Side faces use the mid-step position; the axial faces below are exact time averages,
        // which makes the volume change equal the swept volume.
        for (int d = 0; d < 2; ++d) {
            auto const& a = L.ap[d][mfi].array();
            Box faces = amrex::surroundingNodes(cells, d);
            faces.growLo(d, -1).growHi(d, -1);
            in_double(faces & L.ap[d][mfi].box(), [=] AMREX_GPU_DEVICE (int i, int j, int k) {
                if (a(i,j,k) <= 0) { return; }
                const double zc = plo[2] + k * dx[2];
                double c = 0;
                for (int q = 0; q < NS; ++q) {
                    const int lx = d == 0 ? 7 : q, ly = d == 0 ? q : 7, rx = d == 0 ? 0 : q, ry = d == 0 ? q : 0;
                    auto const& sl = sub(i - (d == 0), j - (d == 1), lx, ly);
                    auto const& sr = sub(i, j, rx, ry);
                    // Neighbouring columns of a convex outline overlap, so their union is one interval.
                    const double s0 = amrex::min(sl[0], sr[0]), s1 = amrex::max(sl[1], sr[1]);
                    if (s1 < s0 || zm + s1 <= zc || zm + s0 >= zc + dx[2]) { continue; }
                    for (int z = 0; z < NS; ++z) {
                        const bool open = ((b(i - (d == 0), j - (d == 1), k, z) >> (lx + NS * ly)) & 1)
                                       && ((b(i,j,k,z) >> (rx + NS * ry)) & 1);
                        if (open) { c += overlap(zm + s0, zm + s1, zc + z * h, zc + (z + 1) * h); }
                    }
                }
                const double f = a(i,j,k) - c / (h * 64);
                a(i,j,k) = f < 1e-10 ? 0.0 : f;
            });
        }
        auto const& az = L.ap[2][mfi].array();
        Box faces = amrex::surroundingNodes(cells, 2);
        faces.growLo(2, -1).growHi(2, -1);
        in_double(faces & L.ap[2][mfi].box(), [=] AMREX_GPU_DEVICE (int i, int j, int k) {
            if (az(i,j,k) <= 0) { return; }
            const double zf = plo[2] + k * dx[2];
            const std::uint64_t open = b(i,j,k-1,7) & b(i,j,k,0);
            double c = 0;
            for (int sy = 0; sy < NS; ++sy) {
            for (int sx = 0; sx < NS; ++sx) {
                if (!((open >> (sx + NS * sy)) & 1)) { continue; }
                auto const& s = sub(i, j, sx, sy);
                if (s[1] < s[0]) { continue; }
                c += z1 > z0 ? overlap(zf - s[1], zf - s[0], z0, z1) / (z1 - z0)
                             : double(zf - s[1] < z0 && z0 < zf - s[0]);
            }}
            const double f = az(i,j,k) - c / 64;
            az(i,j,k) = f < 1e-10 ? 0.0 : f;
        });
    }
}

// Coarse faces under or beside a finer level take the fine openings, so both sides see the same area.
void Solver::sync_apertures ()
{
    for (int lev = finest_level; lev > 0; --lev) {
        for (int d = 0; d < 3; ++d) {
            amrex::average_down_faces(m_lev[lev].ap[d], m_lev[lev-1].ap[d], refRatio(lev-1), geom[lev-1]);
        }
    }
}

void Solver::build_neighborhoods (int lev, int box, Box const& cells)
{
    auto& L = m_lev[lev];
    auto const& v = L.V1[box].const_array();
    auto const& m = L.mask[box].const_array();
    auto const& ax = L.ap[0][box].const_array();
    auto const& ay = L.ap[1][box].const_array();
    auto const& az = L.ap[2][box].const_array();
    auto const& nb = L.nb[box].array();
    auto const& cnt = L.N[box].array();
    // Scores within rounding of each other are equal, and single precision rounds at 6e-8.
    const Real tie = sizeof(Real) == 8 ? 1e-12 : 1e-5;

    ParallelFor(cells & L.nb[box].box(), [=] AMREX_GPU_DEVICE (int i, int j, int k) {
        nb(i,j,k) = 0;
        if (!m(i,j,k) || v(i,j,k) <= 0) { return; }
        int set = 1 << 13;
        Real sum = v(i,j,k);
        while (sum < Real(0.5)) {
            Real best = 0;
            int pick = 0;
            for (int q = 0; q < 27; ++q) {
                if (!((set >> q) & 1)) { continue; }
                const int o[3] = {q % 3 - 1, (q / 3) % 3 - 1, q / 9 - 1};
                for (int d = 0; d < 3; ++d) {
                for (int s = -1; s <= 1; s += 2) {
                    int c[3] = {o[0], o[1], o[2]};
                    c[d] += s;
                    if (c[d] < -1 || c[d] > 1) { continue; }
                    const int id = (c[0] + 1) + 3 * (c[1] + 1) + 9 * (c[2] + 1);
                    if ((set >> id) & 1) { continue; }
                    const int ii = i + c[0], jj = j + c[1], kk = k + c[2];
                    if (!m(ii,jj,kk) || v(ii,jj,kk) <= 0) { continue; }
                    const int fi = i + o[0] + (d == 0 && s > 0), fj = j + o[1] + (d == 1 && s > 0), fk = k + o[2] + (d == 2 && s > 0);
                    const Real a = d == 0 ? ax(fi,fj,fk) : d == 1 ? ay(fi,fj,fk) : az(fi,fj,fk);
                    const Real score = a * v(ii,jj,kk);
                    // Equal candidates are all taken, so the choice has no preferred direction.
                    if (score > best * (1 + tie)) { best = score; pick = 1 << id; }
                    else if (score > 0 && score >= best * (1 - tie)) { pick |= 1 << id; }
                }}
            }
            if (!pick) { break; }
            set |= pick;
            for (int q = 0; q < 27; ++q) {
                if ((pick >> q) & 1) { sum += v(i + q % 3 - 1, j + (q / 3) % 3 - 1, k + q / 9 - 1); }
            }
        }
        nb(i,j,k) = set;
    });
    ParallelFor(cells & L.N[box].box(), [=] AMREX_GPU_DEVICE (int i, int j, int k) {
        int n = 0;
        for (int q = 0; q < 27; ++q) {
            n += (nb(i - (q % 3 - 1), j - ((q / 3) % 3 - 1), k - (q / 9 - 1)) >> q) & 1;
        }
        cnt(i,j,k) = n;
    });
}
