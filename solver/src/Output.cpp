#include "Solver.H"
#include "Kernels.H"
#include <AMReX_ParReduce.H>
#include <AMReX_Print.H>
#include <cmath>
#include <iomanip>
#include <limits>
#include <sstream>

using namespace amrex;

Solver::Totals Solver::totals () const
{
    Totals t;
    for (int lev = 0; lev <= finest_level; ++lev) {
        auto const& L = m_lev[lev];
        auto const dx = geom[lev].CellSizeArray();
        const Real zlo = geom[lev].ProbLo(2), vol = dx[0] * dx[1] * dx[2];
        const Real plane = m_plane_z;
        auto const& U = L.U.const_arrays();
        auto const& v = L.V1.const_arrays();
        auto const& msk = L.mask.const_arrays();
        const auto sum = ParReduce(TypeList<ReduceOpSum, ReduceOpSum, ReduceOpSum, ReduceOpSum, ReduceOpSum, ReduceOpSum>{},
                                   TypeList<Real, Real, Real, Real, Real, Real>{}, L.U, IntVect(0),
            [=] AMREX_GPU_DEVICE (int b, int i, int j, int k) -> GpuTuple<Real, Real, Real, Real, Real, Real> {
                if (!msk[b](i,j,k)) { return {0, 0, 0, 0, 0, 0}; }
                const Real w = v[b](i,j,k) * vol, mass = w * U[b](i,j,k,URHO);
                return {mass, w * U[b](i,j,k,UE), w * U[b](i,j,k,UMZ), w * U[b](i,j,k,UY),
                        zlo + (k + Real(0.5)) * dx[2] > plane ? mass : Real(0), w * U[b](i,j,k,UA)};
            });
        t.mass += amrex::get<0>(sum); t.energy += amrex::get<1>(sum); t.mz += amrex::get<2>(sum);
        t.gas += amrex::get<3>(sum); t.above += amrex::get<4>(sum); t.air += amrex::get<5>(sum);
    }
    return t;
}

// Mass flow in kg/s through the plane, over the last step. The plane should lie on a cell face of every level it crosses.
double Solver::plane_flow () const
{
    double flow = 0;
    for (int lev = 0; lev <= finest_level; ++lev) {
        auto const& L = m_lev[lev];
        auto const dx = geom[lev].CellSizeArray();
        const int k = int(std::lround((m_plane_z - geom[lev].ProbLo(2)) / dx[2]));
        const Real area = dx[0] * dx[1];
        ReduceOps<ReduceOpSum> ops;
        ReduceData<Real> sum(ops);
        for (MFIter mfi(L.U); mfi.isValid(); ++mfi) {
            Box b = mfi.validbox();
            if (k < b.smallEnd(2) || k > b.bigEnd(2)) { continue; }
            b.setRange(2, k);
            auto const& f = L.flux[2][mfi].const_array();
            auto const& m = L.mask[mfi].const_array();
            ops.eval(b, sum, [=] AMREX_GPU_DEVICE (int i, int j, int kk) -> GpuTuple<Real> {
                return {m(i,j,kk) ? f(i,j,kk,URHO) * area : Real(0)};
            });
        }
        flow += amrex::get<0>(sum.value(ops));
    }
    return flow;
}

std::array<double, 5> Solver::wall_loads (Real dt) const
{
    if (dt <= 0) { dt = 1e-9; }
    std::array<double, 5> out{};
    for (int lev = 0; lev <= finest_level; ++lev) {
        auto const& L = m_lev[lev];
        ReduceOps<ReduceOpSum, ReduceOpSum, ReduceOpSum, ReduceOpSum, ReduceOpSum> ops;
        ReduceData<Real, Real, Real, Real, Real> sum(ops);
        for (MFIter mfi(L.U); mfi.isValid(); ++mfi) {
            if (!L.cut[mfi] || !L.active[mfi]) { continue; }
            const WallCells rub = wall_cells(lev, mfi, dt);
            auto const& msk = L.mask[mfi].const_array();
            ops.eval(mfi.validbox(), sum, [=] AMREX_GPU_DEVICE (int i, int j, int k) -> GpuTuple<Real, Real, Real, Real, Real> {
                if (!msk(i,j,k) || rub.v1(i,j,k) <= 0) { return {0, 0, 0, 0, 0}; }
                Real u[NCONS], q[NPRIM];
                for (int m = 0; m < NCONS; ++m) { u[m] = rub.U(i,j,k,m); }
                cons_to_prim(u, q, rub.eos, rub.rmin, rub.pmin);
                const Friction f = rub(i, j, k, q);
                const Real x = rub.x0 + (i + Real(0.5)) * rub.h, y = rub.y0 + (j + Real(0.5)) * rub.h;
                return {f.bullet[2], x * f.bullet[1] - y * f.bullet[0], f.still[2], -f.bullet_heat, -f.heat};
            });
        }
        const auto s = sum.value(ops);
        const double scale = -std::pow(geom[lev].CellSize(0), 3) / dt;
        out[0] += scale * amrex::get<0>(s);
        out[1] += scale * amrex::get<1>(s);
        out[2] += scale * amrex::get<2>(s);
        out[3] += scale * amrex::get<3>(s);
        out[4] += scale * amrex::get<4>(s);
    }
    return out;
}

double Solver::bullet_impulse (Real dt) const
{
    // Outside the grid part of its surface is missing.
    if (m_bullet.base(m_time + dt) + m_bullet.length > geom[0].ProbHi(2)) { return 0; }
    double out = 0;
    const Real p0 = m_p0;
    for (int lev = 0; lev <= finest_level; ++lev) {
        auto const& L = m_lev[lev];
        const Box tube = tube_box(lev, m_time, m_time + dt);
        const Real face = geom[lev].CellSize(0) * geom[lev].CellSize(1), cell = face * geom[lev].CellSize(2);
        ReduceOps<ReduceOpSum> ops;
        ReduceData<Real> sum(ops);
        for (MFIter mfi(L.U); mfi.isValid(); ++mfi) {
            const Box bx = mfi.validbox() & tube;
            if (bx.isEmpty() || !L.active[mfi]) { continue; }
            const WallCells rub = wall_cells(lev, mfi, dt);
            auto const& msk = L.mask[mfi].const_array();
            ops.eval(bx, sum, [=] AMREX_GPU_DEVICE (int i, int j, int k) -> GpuTuple<Real> {
                const Real v0 = rub.v0(i,j,k), v1 = rub.v1(i,j,k);
                if (!msk(i,j,k) || (v0 <= 0 && v1 <= 0)) { return {0}; }
                Real A[3] = {rub.ax(i,j,k) - rub.ax(i+1,j,k), rub.ay(i,j,k) - rub.ay(i,j+1,k), rub.az(i,j,k) - rub.az(i,j,k+1)}, M[3] = {};
                const Real area = std::sqrt(A[0]*A[0] + A[1]*A[1] + A[2]*A[2]);
                if (area <= 0) { return {0}; }
                // The same wall state as in update(), so the bullet gets what the gas loses.
                const int kq = v0 <= 0 ? k - 1 : k;
                Real u[NCONS], q[NPRIM];
                for (int m = 0; m < NCONS; ++m) { u[m] = rub.U(i,j,kq,m); }
                cons_to_prim(u, q, rub.eos, rub.rmin, rub.pmin);
                const Real un = (q[QU] * A[0] + q[QV] * A[1] + q[QW] * A[2] - (v1 - v0) / rub.dtdx) / area;
                rub.split(i, j, k, A, M);
                Real J = (wall_pressure(q, un, rub.eos) - p0) * M[2] * face * dt;
                if (rub.wall.on) { J -= rub(i, j, k, q).bullet[2] * cell; }
                return {J};
            });
        }
        out += amrex::get<0>(sum.value(ops));
    }
    // A GPU adds in any order; dropping the last digits keeps runs repeatable.
    return float(out);
}

void Solver::locate_probes ()
{
    for (auto& p : m_probes) {
        p.lev = -1;
        for (int lev = finest_level; lev >= 0 && p.lev < 0; --lev) {
            const IntVect iv = geom[lev].CellIndex(p.x.begin());
            auto const hits = boxArray(lev).intersections(Box(iv, iv));
            if (!hits.empty()) { p.lev = lev; p.box = hits[0].first; p.iv = iv; }
        }
        if (p.lev < 0) { amrex::Abort("probe " + p.name + " is outside the domain"); }
    }
    std::vector<ProbeCell> cells;
    for (auto const& p : m_probes) {
        cells.push_back({m_lev[p.lev].U[p.box].const_array(), m_lev[p.lev].V1[p.box].const_array(), p.iv});
    }
    m_probe_cells = to_device(cells);
}

void Solver::write_probes ()
{
    const int n = int(m_probes.size());
    Gpu::DeviceVector<Real> found(2 * n);
    std::vector<Real> pT(2 * n);
    if (n > 0) {
        auto const* cell = m_probe_cells.data();
        auto* out = found.data();
        const Eos eos = m_eos;
        const Real rmin = m_rho_min, pmin = m_p_min;
        ParallelFor(n, [=] AMREX_GPU_DEVICE (int c) {
            auto const& p = cell[c];
            out[2*c] = -1;
            if (p.V(p.iv) <= 0) { return; }
            Real u[NCONS], q[NPRIM];
            for (int m = 0; m < NCONS; ++m) { u[m] = p.U(p.iv, m); }
            cons_to_prim(u, q, eos, rmin, pmin);
            out[2*c] = q[QP];
            out[2*c+1] = eos.temperature(q[QRHO], q[QP], q[QY]);
        });
        Gpu::copy(Gpu::deviceToHost, found.begin(), found.end(), pT.begin());
    }
    m_probe_file << m_time;
    for (int c = 0; c < n; ++c) {
        if (pT[2*c] < 0) { m_probe_file << ",nan,nan"; }
        else { m_probe_file << ',' << pT[2*c] << ',' << pT[2*c+1]; }
    }
    m_probe_file << '\n';
}

void Solver::write_diag (Real dt)
{
    const Totals t = totals();
    Real pmax = 0, pmin = 1e30, rmin = 1e30, tmax = 0, smax = 0;
    const Eos eos = m_eos;
    const Real rho_min = m_rho_min, p_min = m_p_min;
    for (int lev = 0; lev <= finest_level; ++lev) {
        auto const& L = m_lev[lev];
        auto const& U = L.U.const_arrays();
        auto const& v = L.V1.const_arrays();
        auto const& msk = L.mask.const_arrays();
        const auto r = ParReduce(TypeList<ReduceOpMax, ReduceOpMin, ReduceOpMin, ReduceOpMax, ReduceOpMax>{},
                                 TypeList<Real, Real, Real, Real, Real>{}, L.U, IntVect(0),
            [=] AMREX_GPU_DEVICE (int b, int i, int j, int k) -> GpuTuple<Real, Real, Real, Real, Real> {
                if (v[b](i,j,k) <= 0 || !msk[b](i,j,k)) { return {0, 1e30, 1e30, 0, 0}; }
                Real u[NCONS], q[NPRIM];
                for (int m = 0; m < NCONS; ++m) { u[m] = U[b](i,j,k,m); }
                cons_to_prim(u, q, eos, rho_min, p_min);
                return {q[QP], q[QP], q[QRHO], eos.temperature(q[QRHO], q[QP], q[QY]),
                        std::sqrt(q[QU]*q[QU] + q[QV]*q[QV] + q[QW]*q[QW])};
            });
        pmax = std::max(pmax, amrex::get<0>(r));
        pmin = std::min(pmin, amrex::get<1>(r));
        rmin = std::min(rmin, amrex::get<2>(r));
        tmax = std::max(tmax, amrex::get<3>(r));
        smax = std::max(smax, amrex::get<4>(r));
    }
    m_diag_file << m_step << ',' << m_time << ',' << dt << ',' << t.mass << ',' << t.energy << ',' << t.mz << ','
                << t.gas << ',' << t.above << ',' << pmax << ',' << pmin << ',' << rmin << ',' << tmax << ',' << smax << ','
                << (m_bullet.active ? m_bullet.base(m_time) : 0.0) << ',' << m_fixes << ','
                << plane_flow() << ',' << (m_bullet.active ? m_bullet.speed(m_time) : 0.0) << ',' << (dt > 0 ? m_impulse / dt : 0.0);
    if (m_wall.on) { for (double v : wall_loads(dt)) { m_diag_file << ',' << v; } }
    m_diag_file << ',' << t.air << std::endl;
    m_probe_file.flush();
}

// Mid-plane (y just above 0) of every level: int32 lev,ilo,ihi,klo,khi, then float32 V,p,T,rho,u,w,Y,v,A with i fastest.
// v, the swirl through the plane, is NaN without wall friction, so nine values always mean the same. A isn't clamped, so overshoot would show.
void Solver::write_slice ()
{
    std::ostringstream name;
    name << m_out << "/slice_" << std::setw(5) << std::setfill('0') << m_nslice++ << ".bin";
    std::ofstream f(name.str(), std::ios::binary);
    const double head[2] = {m_time, m_bullet.active ? m_bullet.base(m_time) : 0.0};
    f.write(reinterpret_cast<char const*>(head), sizeof(head));
    const Eos eos = m_eos;
    const Real rmin = m_rho_min, pmin = m_p_min;
    constexpr int nv = 9;
    const bool swirl = m_wall.on;
    for (int lev = 0; lev <= finest_level; ++lev) {
        auto const& L = m_lev[lev];
        // The row of cells just above the axis. In single precision 1e-9 m is lost beside the grid's edge.
        const Real above = sizeof(Real) == 8 ? 1e-9 : 1e-6;
        const int j = geom[lev].CellIndex(RealVect(geom[lev].ProbLo(0), above, geom[lev].ProbLo(2)).begin())[1];
        const double g[3] = {geom[lev].ProbLo(0), geom[lev].ProbLo(2), geom[lev].CellSize(0)};
        for (MFIter mfi(L.U); mfi.isValid(); ++mfi) {
            const Box b = mfi.validbox();
            if (j < b.smallEnd(1) || j > b.bigEnd(1)) { continue; }
            const std::int32_t h[5] = {lev, b.smallEnd(0), b.bigEnd(0), b.smallEnd(2), b.bigEnd(2)};
            f.write(reinterpret_cast<char const*>(h), sizeof(h));
            f.write(reinterpret_cast<char const*>(g), sizeof(g));
            Box flat = b;
            flat.setRange(1, j);
            BaseFab<float> out(flat, nv, The_Pinned_Arena());
            auto const& d = out.array();
            auto const& U = L.U[mfi].const_array();
            auto const& v = L.V1[mfi].const_array();
            ParallelFor(flat, [=] AMREX_GPU_DEVICE (int i, int jj, int k) {
                Real u[NCONS], q[NPRIM];
                for (int m = 0; m < NCONS; ++m) { u[m] = U(i,jj,k,m); }
                cons_to_prim(u, q, eos, rmin, pmin);
                const Real vals[nv] = {v(i,jj,k), q[QP], eos.temperature(q[QRHO], q[QP], q[QY]), q[QRHO], q[QU], q[QW], q[QY],
                                       swirl ? q[QV] : std::numeric_limits<Real>::quiet_NaN(), u[UA] / q[QRHO]};
                for (int m = 0; m < nv; ++m) { d(i,jj,k,m) = float(vals[m]); }
            });
            Gpu::streamSynchronize();
            f.write(reinterpret_cast<char const*>(out.dataPtr()), std::streamsize(out.size() * 4));
        }
    }
    check_written(f, name.str());
}

// The next 3D output file of a kind, begun with what they all begin with:
// float64 time, bullet base; int32 nx,ny,nz; float32 x0,y0,z0,dx (first cell's corner).
std::ofstream Solver::open_frame (std::string const& kind, Geometry const& g, Box const& region, std::string& path) const
{
    std::ostringstream name;
    name << m_out << "/" << kind << "_" << std::setw(5) << std::setfill('0') << m_nfield << ".bin";
    path = name.str();
    std::ofstream f(path, std::ios::binary);
    const auto lo = amrex::lbound(region);
    const auto len = amrex::length(region);
    const double head[2] = {m_time, m_bullet.active ? m_bullet.base(m_time) : 0.0};
    const std::int32_t dims[3] = {len.x, len.y, len.z};
    const float grid[4] = {float(g.ProbLo(0) + lo.x * g.CellSize(0)), float(g.ProbLo(1) + lo.y * g.CellSize(1)),
                           float(g.ProbLo(2) + lo.z * g.CellSize(2)), float(g.CellSize(0))};
    f.write(reinterpret_cast<char const*>(head), sizeof(head));
    f.write(reinterpret_cast<char const*>(dims), sizeof(dims));
    f.write(reinterpret_cast<char const*>(grid), sizeof(grid));
    return f;
}

// 3D box, after what open_frame writes: float32 scale[4], then int16 u,v,w,p with x fastest. Value = int16 * scale, and -32768 marks solid.
// With gas the four values are temperature in K, propellant gas share, outside air share and density in kg/m3.
void Solver::write_field (char const* kind, std::vector<Real> const& box, int level, bool gas) const
{
    const int out = std::min(level, finest_level);
    auto const& g = geom[out];
    const Box region = Box(g.CellIndex(box.data()), g.CellIndex(box.data() + 3)) & g.Domain();
    const std::size_t n = std::size_t(region.numPts());
    const float solid = std::nanf("");
    BaseFab<float> gathered(region, 4, The_Pinned_Arena());
    float* d = gathered.dataPtr();
    std::fill_n(d, 4 * n, solid);
    auto const& a = gathered.array();
    const Eos eos = m_eos;
    const Real rmin = m_rho_min, pmin = m_p_min;
    for (int lev = 0; lev <= out; ++lev) {
        auto const& L = m_lev[lev];
        const int r = 1 << (out - lev);
        for (MFIter mfi(L.U); mfi.isValid(); ++mfi) {
            const Box b = amrex::refine(mfi.validbox(), r) & region;
            if (b.isEmpty()) { continue; }
            auto const& U = L.U[mfi].const_array();
            auto const& v = L.V1[mfi].const_array();
            ParallelFor(b, [=] AMREX_GPU_DEVICE (int i, int j, int k) {
                const IntVect iv = amrex::coarsen(IntVect(i, j, k), r);
                if (v(iv) <= 0) { for (int m = 0; m < 4; ++m) { a(i,j,k,m) = solid; } return; }
                Real u[NCONS], q[NPRIM];
                for (int m = 0; m < NCONS; ++m) { u[m] = U(iv, m); }
                cons_to_prim(u, q, eos, rmin, pmin);
                if (gas) {
                    a(i,j,k,0) = float(eos.temperature(q[QRHO], q[QP], q[QY])); a(i,j,k,1) = float(q[QY]);
                    a(i,j,k,2) = float(u[UA] / q[QRHO]); a(i,j,k,3) = float(q[QRHO]);
                    return;
                }
                a(i,j,k,0) = float(q[QU]); a(i,j,k,1) = float(q[QV]); a(i,j,k,2) = float(q[QW]); a(i,j,k,3) = float(q[QP]);
            });
        }
    }
    float scale[4];
    std::vector<std::int16_t> s(4 * n);
    for (std::size_t m = 0; m < 4; ++m) {
        float top = 1e-30f;
        for (std::size_t c = 0; c < n; ++c) { if (!std::isnan(d[m * n + c])) { top = std::max(top, std::abs(d[m * n + c])); } }
        scale[m] = top / 32767;
        for (std::size_t c = 0; c < n; ++c) {
            const float x = d[m * n + c];
            s[m * n + c] = std::isnan(x) ? std::int16_t(-32768) : std::int16_t(std::lround(x / scale[m]));
        }
    }
    std::string path;
    std::ofstream f = open_frame(kind, g, region, path);
    f.write(reinterpret_cast<char const*>(scale), sizeof(scale));
    f.write(reinterpret_cast<char const*>(s.data()), std::streamsize(s.size() * 2));
    check_written(f, path);
}

namespace {
// A copy that host code can read.
template <class FAB>
FabArray<FAB> to_host (FabArray<FAB> const& from, int ncomp, int ng)
{
    FabArray<FAB> to(from.boxArray(), from.DistributionMap(), ncomp, ng, MFInfo().SetArena(The_Pinned_Arena()));
    amrex::Copy(to, from, 0, 0, ncomp, ng);
    Gpu::streamSynchronize();
    return to;
}
}

void Solver::list_stranded () const
{
    for (int lev = 0; lev <= finest_level; ++lev) {
        auto const& L = m_lev[lev];
        auto const v = to_host<FArrayBox>(L.V1, 1, 1);
        auto const nb = to_host<IArrayBox>(L.nb, 1, 0);
        auto const mask = to_host<IArrayBox>(L.mask, 1, 1);
        long count = 0, shown = 0;
        for (MFIter mfi(v); mfi.isValid(); ++mfi) {
            auto const& V = v[mfi].const_array();
            auto const& n = nb[mfi].const_array();
            auto const& m = mask[mfi].const_array();
            amrex::LoopOnCpu(mfi.validbox(), [&] (int i, int j, int k) {
                if (!n(i,j,k)) { return; }
                double sum = 0;
                for (int q = 0; q < 27; ++q) {
                    if ((n(i,j,k) >> q) & 1) { sum += V(i + q % 3 - 1, j + (q / 3) % 3 - 1, k + q / 9 - 1); }
                }
                if (sum >= 0.5) { return; }
                ++count;
                int covered = 0;
                for (int d = 0; d < 3; ++d) {
                    for (int s = -1; s <= 1; s += 2) {
                        const IntVect o = IntVect(i, j, k) + s * IntVect::TheDimensionVector(d);
                        covered += !m(o) && V(o) > 0;
                    }
                }
                if (shown++ < 8) {
                    amrex::Print() << "  stranded: level " << lev << " x " << (geom[lev].ProbLo(0) + (i + 0.5) * geom[lev].CellSize(0)) * 1e3
                                   << " y " << (geom[lev].ProbLo(1) + (j + 0.5) * geom[lev].CellSize(1)) * 1e3
                                   << " z " << (geom[lev].ProbLo(2) + (k + 0.5) * geom[lev].CellSize(2)) * 1e3 << " mm, volume " << V(i,j,k)
                                   << ", merged " << sum << ", open neighbours on another level " << covered << "\n";
                }
            });
        }
        amrex::Print() << "level " << lev << ": " << count << " stranded cells\n";
    }
}

std::string Solver::list_floored (int lev, bool lost)
{
    const int most = lost ? 4 : 12;
    int found = 0;
    int& shown = lost ? found : m_dumps;
    std::ostringstream first;
    auto const& L = m_lev[lev];
    auto const U = to_host<FArrayBox>(L.U, NCONS, 1);
    auto const Q = to_host<FArrayBox>(L.Q, NCONS, 1);
    auto const v0 = to_host<FArrayBox>(L.V0, 1, 1);
    auto const v1 = to_host<FArrayBox>(L.V1, 1, 1);
    auto const N = to_host<FArrayBox>(L.N, 1, 1);
    auto const nb = to_host<IArrayBox>(L.nb, 1, 1);
    auto const mask = to_host<IArrayBox>(L.mask, 1, 1);
    for (MFIter mfi(U); mfi.isValid(); ++mfi) {
        auto const& u = U[mfi].const_array();
        auto const& q = Q[mfi].const_array();
        const Box bx = mfi.validbox();
        amrex::LoopOnCpu(bx, [&] (int i, int j, int k) {
            const IntVect iv(i, j, k);
            if (!mask[mfi](iv) || v1[mfi](iv) <= 0 || shown >= most) { return; }
            Real c[NCONS], p[NPRIM];
            for (int m = 0; m < NCONS; ++m) { c[m] = u(i,j,k,m); }
            if (is_lost(c) != lost) { return; }
            cons_to_prim(c, p, m_eos, m_rho_min, m_p_min);
            if (!lost && c[URHO] > 1.001 * m_rho_min && p[QP] > 1.001 * m_p_min) { return; }
            if (lost && shown == 0) {
                char const* names[NCONS] = {"rho", "mx", "my", "mz", "E", "Y", "k", "eps", "air"};
                auto at = [&] (int d) { return (geom[lev].ProbLo(d) + (iv[d] + 0.5) * geom[lev].CellSize(d)) * 1e3; };
                first << " at " << m_time * 1e3 << " ms, step " << m_step << ", x " << at(0) << " y " << at(1) << " z " << at(2)
                      << " mm, level " << lev << " (" << geom[lev].CellSize(0) * 1e3 << " mm cells), in";
                for (int m = 0; m < NCONS; ++m) { if (amrex::isnan(c[m])) { first << ' ' << names[m]; } }
            }
            ++shown;
            amrex::Print() << (lost ? "NaN cell" : "floored") << ": step " << m_step << " t " << m_time << " bullet " << (m_bullet.active ? m_bullet.base(m_time) : 0.0)
                           << " level " << lev << " box " << bx << " cell " << iv << " at";
            for (int d = 0; d < 3; ++d) { amrex::Print() << ' ' << (geom[lev].ProbLo(d) + (iv[d] + 0.5) * geom[lev].CellSize(d)) * 1e3; }
            amrex::Print() << " mm\n";
            for (int s = 0; s < 7; ++s) {
                const int d = (s - 1) / 2;
                const IntVect o = s == 0 ? iv : iv + (s % 2 ? -1 : 1) * IntVect::TheDimensionVector(d);
                amrex::Print() << (s == 0 ? "   itself" : "   beside") << " mask " << mask[mfi](o) << " V0 " << v0[mfi](o) << " V1 " << v1[mfi](o)
                               << " count " << N[mfi](o) << " set " << nb[mfi](o) << " | U";
                for (int m = 0; m < NCONS; ++m) { amrex::Print() << ' ' << u(o, m); }
                amrex::Print() << " | before merging";
                for (int m = 0; m < NCONS; ++m) { amrex::Print() << ' ' << q(o, m); }
                amrex::Print() << "\n";
            }
        });
    }
    return first.str();
}
