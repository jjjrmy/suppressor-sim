#include "Solver.H"
#include <AMReX_GpuAtomic.H>
#include <cmath>
#include <iomanip>

using namespace amrex;

CanCells Solver::can_cells (int lev, Real z1) const
{
    if (!m_rec.can) { return {}; }
    auto const& g = geom[lev];
    const Real h = g.CellSize(2), lo = g.ProbLo(2);
    // A plane on a cell face has to land on it. In single precision its place among the cells is only good to about 1e-4 of a cell.
    const Real slack = sizeof(Real) == 8 ? 1e-6 : 1e-2;
    return {int(std::ceil((m_rec.z0 - lo) / h - slack)), int(std::floor((z1 - lo) / h + slack)),
            m_rec.r, g.ProbLo(0), g.ProbLo(1), g.CellSize(0)};
}

// Sets up the tables. On a restart they already exist, and read_checkpoint opens them.
void Solver::open_records ()
{
    if (!m_rec.on) { return; }
    std::string names, heat;
    for (auto const& n : m_rec.names) { names += ",p_" + n; heat += ",q_" + n; }
    std::vector<std::pair<std::string, std::string>> want{
        {"exit.csv", "t_s,mdot_kg_s,momentum_N,enthalpy_W,area_m2,gas_mdot_kg_s"}};
    if (m_rec.can) { want.push_back({"live.csv", "t_s,can_p_max_Pa,can_gas_kg,cap_T_K,can_force_N,can_heat_W,bullet_base_m,can_outside_air_kg,front_outside_air_kg_s"}); }
    if (!m_rec.names.empty()) {
        want.push_back({"chambers.csv", "t_s" + names});
        want.push_back({"heat.csv", "t_s" + heat});
    }
    m_bin_z = int(std::ceil((geom[0].ProbHi(2) - geom[0].ProbLo(2)) / BIN));
    m_bin_r = int(std::ceil(m_rec.r / BIN)) + 2;
    m_bins.assign(std::size_t(6) * m_bin_z * m_bin_r, 0.0);
    for (auto const& w : want) {
        m_tables.emplace_back(w.first, std::ofstream());
        if (m_restart) { continue; }
        m_tables.back().second.open(m_out + "/" + w.first, std::ios::binary);
        m_tables.back().second << w.second << '\n';
    }
    for (auto& t : m_tables) { t.second.precision(8); }
}

void Solver::write_records (Real dt)
{
    // Sums: mass flow, momentum, enthalpy, area, gas flow and flow times temperature through the exit plane; force, heat and
    // gas for the can; outside air in the can behind record.front and its flow through there; then pressure times volume, volume and heat for each chamber.
    enum { MDOT, MOMENTUM, ENTHALPY, AREA, GAS_FLOW, FLOW_T, FORCE, HEAT, GAS, AIR, AIR_FLOW, CHAMBERS };
    const int nc = int(m_rec.names.size());
    std::vector<double> zero(CHAMBERS + 3 * nc, 0.0);
    auto sums = to_device(zero);
    auto* sum = sums.data();
    auto const edges = to_device(m_rec.edges);
    auto const* edge = edges.data();
    auto const spots = to_device(m_rec.spots);
    auto const* spot = spots.data();
    auto add = [=] AMREX_GPU_DEVICE (int m, Real value) { HostDevice::Atomic::Add(&sum[m], double(value)); };
    const Real ball = std::max(Real(0.002), Real(1.01) * geom[finest_level].CellSize(0));
    const Eos eos = m_eos;
    const Real rmin = m_rho_min, pmin = m_p_min, p0 = m_p0, reach = m_rec.r, z0 = m_rec.z0, z1 = m_plane_z;
    const Real plane = m_plane_z + 1.5 * geom[finest_level].CellSize(2);
    const bool can = m_rec.can;
    Real top = 0;
    for (int lev = 0; lev <= finest_level; ++lev) {
        auto const& L = m_lev[lev];
        auto const dx = geom[lev].CellSizeArray();
        auto const plo = geom[lev].ProbLoArray();
        const Real cell = dx[0] * dx[1] * dx[2], face = dx[0] * dx[1];
        auto index = [&] (Real x, int d) { return int(std::floor((x - plo[d]) / dx[d])); };
        const Box tube(IntVect(index(-reach, 0), index(-reach, 1), index(z0, 2)), IntVect(index(reach, 0), index(reach, 1), index(z1, 2)));
        const int kp = index(plane, 2);
        const CanCells held = can_cells(lev, m_rec.front);
        ReduceOps<ReduceOpMax> ops;
        ReduceData<Real> most(ops);
        for (MFIter mfi(L.U); mfi.isValid(); ++mfi) {
            if (!L.active[mfi]) { continue; }
            auto const& U = L.U[mfi].const_array();
            auto const& v = L.V1[mfi].const_array();
            auto const& msk = L.mask[mfi].const_array();
            auto inside = [=] AMREX_GPU_DEVICE (int i, int j) {
                return std::hypot(plo[0] + (i + Real(0.5)) * dx[0], plo[1] + (j + Real(0.5)) * dx[1]) < reach;
            };
            Box flat = mfi.validbox() & tube;
            flat.setRange(2, kp);
            if (flat.smallEnd(0) <= flat.bigEnd(0) && flat.smallEnd(1) <= flat.bigEnd(1) && kp >= mfi.validbox().smallEnd(2) && kp <= mfi.validbox().bigEnd(2)) {
                in_double(flat, [=] AMREX_GPU_DEVICE (int i, int j, int k) {
                    if (!msk(i,j,k) || v(i,j,k) <= 0 || !inside(i, j)) { return; }
                    Real u[NCONS], q[NPRIM];
                    for (int m = 0; m < NCONS; ++m) { u[m] = U(i,j,k,m); }
                    cons_to_prim(u, q, eos, rmin, pmin);
                    if (q[QW] <= 0) { return; }
                    const auto mix = eos.mix(q[QY]);
                    const Real T = eos.temperature(q[QRHO], q[QP], q[QY]), flow = q[QRHO] * q[QW] * face * v(i,j,k);
                    add(MDOT, flow);
                    add(MOMENTUM, flow * q[QW] + (q[QP] - p0) * face * v(i,j,k));
                    add(ENTHALPY, flow * ((mix.cv + mix.R) * T + mix.b * q[QP] + Real(0.5) * (q[QU]*q[QU] + q[QV]*q[QV] + q[QW]*q[QW])));
                    if (q[QW] > 100) { add(AREA, face * v(i,j,k)); }
                    add(GAS_FLOW, flow * q[QY]);
                    add(FLOW_T, flow * T);
                });
            }
            // The last step's own fluxes through the front faces of the cells weighed below, so the two add up. Rearward is negative.
            Box front = mfi.validbox();
            if (can && held.k1 >= front.smallEnd(2) && held.k1 <= front.bigEnd(2)) {
                front.setRange(2, held.k1);
                auto const& f = L.flux[2][mfi].const_array();
                in_double(front, [=] AMREX_GPU_DEVICE (int i, int j, int k) {
                    if (msk(i,j,k) && held.within(i, j)) { add(AIR_FLOW, f(i,j,k,UA) * face); }
                });
            }
            const Box bx = mfi.validbox() & tube;
            if (!can || bx.isEmpty()) { continue; }
            const bool cut = L.cut[mfi];
            const WallCells rub = wall_cells(lev, mfi, dt);
            auto const& who = L.who[mfi].const_array();
            auto const each = [=] AMREX_GPU_DEVICE (int i, int j, int k) -> GpuTuple<Real> {
                if (!msk(i,j,k) || v(i,j,k) <= 0) { return {Real(0)}; }
                const Real z = plo[2] + (k + Real(0.5)) * dx[2];
                Real u[NCONS], q[NPRIM];
                for (int m = 0; m < NCONS; ++m) { u[m] = U(i,j,k,m); }
                cons_to_prim(u, q, eos, rmin, pmin);
                int c = -1;
                for (int n = 0; n < nc; ++n) { if (z >= edge[n] && z < edge[n+1]) { c = n; } }
                const bool within = inside(i, j);
                if (held(i, j, k)) { add(AIR, u[UA] * cell * v(i,j,k)); }
                if (within) {
                    add(GAS, u[UY] * cell * v(i,j,k));
                    const Real x = plo[0] + (i + Real(0.5)) * dx[0], y = plo[1] + (j + Real(0.5)) * dx[1];
                    for (int n = 0; n < nc; ++n) {
                        auto const& s = spot[n];
                        if ((x-s[0])*(x-s[0]) + (y-s[1])*(y-s[1]) + (z-s[2])*(z-s[2]) > ball * ball) { continue; }
                        add(CHAMBERS + 3*n, q[QP] * cell * v(i,j,k));
                        add(CHAMBERS + 3*n + 1, cell * v(i,j,k));
                    }
                }
                if (cut) {
                    const Friction f = rub(i, j, k, q);
                    const Real a = std::sqrt(f.area[0]*f.area[0] + f.area[1]*f.area[1] + f.area[2]*f.area[2]);
                    const int side = 2 * who(i,j,k) + who(i-1,j,k) + who(i+1,j,k) + who(i,j-1,k) + who(i,j+1,k) + who(i,j,k-1) + who(i,j,k+1);
                    if (a > 0 && side <= 0) {
                        const Real un = (q[QU] * f.area[0] + q[QV] * f.area[1] + q[QW] * f.area[2]) / a, heat = f.heat * cell / dt;
                        add(FORCE, (wall_pressure(q, un, eos) - p0) * f.area[2] * face - f.still[2] * cell / dt);
                        add(HEAT, heat);
                        if (c >= 0 && within) { add(CHAMBERS + 3*c + 2, heat); }
                    }
                }
                return {within ? q[QP] : Real(0)};
            };
#ifdef AMREX_USE_SYCL
            Gpu::streamSynchronize();
            amrex::LoopOnCpu(bx, [&] (int i, int j, int k) { top = std::max(top, amrex::get<0>(each(i, j, k))); });
#else
            ops.eval(bx, most, each);
#endif
        }
        top = std::max(top, amrex::get<0>(most.value(ops)));
    }
    std::vector<double> s(zero.size());
    Gpu::copy(Gpu::deviceToHost, sums.begin(), sums.end(), s.begin());
    for (auto& [name, f] : m_tables) {
        f << m_time;
        if (name == "exit.csv") { for (int m = MDOT; m <= GAS_FLOW; ++m) { f << ',' << s[m]; } }
        else if (name == "live.csv") {
            f << ',' << top << ',' << s[GAS] << ',' << (s[MDOT] > 0 ? s[FLOW_T] / s[MDOT] : m_T0) << ',' << s[FORCE] << ',' << s[HEAT] << ','
              << (m_bullet.active ? m_bullet.base(m_time) : 0.0) << ',' << s[AIR] << ',' << s[AIR_FLOW];
        }
        else if (name == "chambers.csv") { for (int c = 0; c < nc; ++c) { f << ',' << s[CHAMBERS + 3*c] / std::max(s[CHAMBERS + 3*c + 1], 1e-30); } }
        else { for (int c = 0; c < nc; ++c) { f << ',' << s[CHAMBERS + 3*c + 2]; } }
        f << '\n';
    }
    while (m_next_rec <= m_time * (1 + 1e-12)) { m_next_rec += m_rec.dt; }
}

// Heat going into the can's walls during the last step, on the cells of m_wall_level. After what open_frame writes:
// int32 n, then for the n cells that hold wall float32 area[n] in m2, float32 flux[n] in W/m2 and int16 i[n], j[n], k[n] from 0 in the box.
// It covers what can_heat_W in live.csv does, so area times flux adds up to that. n is 0 at the start, with no step to go by.
void Solver::write_wall_flux (Real dt) const
{
    const int out = std::min(m_wall_level, finest_level);
    auto tube = [&] (int lev) {
        auto index = [&] (Real x, int d) { return int(std::floor((x - geom[lev].ProbLo(d)) / geom[lev].CellSize(d))); };
        const Real r = m_rec.r;
        return Box(IntVect(index(-r, 0), index(-r, 1), index(m_rec.z0, 2)), IntVect(index(r, 0), index(r, 1), index(m_plane_z, 2))) & geom[lev].Domain();
    };
    const Box region = tube(out);
    const std::size_t n = std::size_t(region.numPts());
    std::vector<Real> total(2 * n, Real(0));
    if (dt > 0) {
        auto sums = to_device(total);
        auto* sum = sums.data();
        const Eos eos = m_eos;
        const Real rmin = m_rho_min, pmin = m_p_min;
        for (int lev = 0; lev <= finest_level; ++lev) {
            auto const& L = m_lev[lev];
            const Real h = geom[lev].CellSize(0), face = h * h, power = face * h / dt;
            // A coarser cell goes whole into the output cell at its middle, so the sum holds.
            const int fine = lev > out ? 1 << (lev - out) : 1, coarse = lev < out ? 1 << (out - lev) : 1;
            for (MFIter mfi(L.U); mfi.isValid(); ++mfi) {
                const Box bx = mfi.validbox() & tube(lev);
                if (bx.isEmpty() || !L.cut[mfi] || !L.active[mfi]) { continue; }
                const WallCells rub = wall_cells(lev, mfi, dt);
                auto const& msk = L.mask[mfi].const_array();
                auto const& who = L.who[mfi].const_array();
                ParallelFor(bx, [=] AMREX_GPU_DEVICE (int i, int j, int k) {
                    if (!msk(i,j,k) || rub.v1(i,j,k) <= 0) { return; }
                    // Above 0 is the barrel's wall.
                    if (2 * who(i,j,k) + who(i-1,j,k) + who(i+1,j,k) + who(i,j-1,k) + who(i,j+1,k) + who(i,j,k-1) + who(i,j,k+1) > 0) { return; }
                    Real u[NCONS], q[NPRIM];
                    for (int m = 0; m < NCONS; ++m) { u[m] = rub.U(i,j,k,m); }
                    cons_to_prim(u, q, eos, rmin, pmin);
                    const Friction f = rub(i, j, k, q);
                    const Real a = std::sqrt(f.area[0]*f.area[0] + f.area[1]*f.area[1] + f.area[2]*f.area[2]);
                    if (a <= 0) { return; }
                    IntVect at = amrex::coarsen(IntVect(i, j, k), fine) * coarse + coarse / 2;
                    at.min(region.bigEnd());
                    at.max(region.smallEnd());
                    const auto cell = region.index(at);
                    HostDevice::Atomic::Add(&sum[cell], a * face);
                    HostDevice::Atomic::Add(&sum[n + cell], f.heat * power);
                });
            }
        }
        Gpu::copy(Gpu::deviceToHost, sums.begin(), sums.end(), total.begin());
    }
    std::vector<float> area, flux;
    std::vector<std::int16_t> place[3];
    const auto len = amrex::length(region);
    for (std::size_t c = 0; c < n; ++c) {
        if (total[c] <= 0) { continue; }
        area.push_back(float(total[c]));
        flux.push_back(float(total[n + c] / total[c]));
        place[0].push_back(std::int16_t(c % len.x));
        place[1].push_back(std::int16_t(c / len.x % len.y));
        place[2].push_back(std::int16_t(c / len.x / len.y));
    }
    std::string path;
    std::ofstream f = open_frame("wall", geom[out], region, path);
    const std::int32_t count = std::int32_t(area.size());
    f.write(reinterpret_cast<char const*>(&count), sizeof(count));
    for (auto const* v : {&area, &flux}) { f.write(reinterpret_cast<char const*>(v->data()), std::streamsize(v->size() * 4)); }
    for (auto const& v : place) { f.write(reinterpret_cast<char const*>(v.data()), std::streamsize(v.size() * 2)); }
    check_written(f, path);
}

void Solver::bank_heat ()
{
    if (!m_rec.on) { return; }
    const std::size_t n = m_bins.size() / 3;
    auto fresh = to_device(std::vector<double>(m_bins.size(), 0.0));
    auto* bin = fresh.data();
    const int nz = m_bin_z, nr = m_bin_r;
    const Real zlo = geom[0].ProbLo(2), width = BIN;
    const Eos eos = m_eos;
    const Real rmin = m_rho_min, pmin = m_p_min;
    for (int lev = 0; lev <= finest_level; ++lev) {
        auto& L = m_lev[lev];
        auto const plo = geom[lev].ProbLoArray();
        const Real h = geom[lev].CellSize(0);
        for (MFIter mfi(L.U); mfi.isValid(); ++mfi) {
            if (!L.cut[mfi] || !L.active[mfi]) { continue; }
            const WallCells rub = wall_cells(lev, mfi, 1e-9);
            auto const& msk = L.mask[mfi].const_array();
            auto const& taken = L.heat[mfi].const_array();
            auto const& who = L.who[mfi].const_array();
            in_double(mfi.validbox(), [=] AMREX_GPU_DEVICE (int i, int j, int k) {
                if (!msk(i,j,k)) { return; }
                Real u[NCONS], q[NPRIM];
                for (int m = 0; m < NCONS; ++m) { u[m] = rub.U(i,j,k,m); }
                cons_to_prim(u, q, eos, rmin, pmin);
                const Friction f = rub(i, j, k, q);
                const Real a = std::sqrt(f.area[0]*f.area[0] + f.area[1]*f.area[1] + f.area[2]*f.area[2]);
                if (a < Real(1e-6) && taken(i,j,k,1) == 0) { return; }
                const int side = 2 * who(i,j,k) + who(i-1,j,k) + who(i+1,j,k) + who(i,j-1,k) + who(i,j+1,k) + who(i,j,k-1) + who(i,j,k+1);
                const Real r = std::hypot(plo[0] + (i + Real(0.5)) * h, plo[1] + (j + Real(0.5)) * h);
                const int iz = amrex::min(int((plo[2] + (k + Real(0.5)) * h - zlo) / width), nz - 1), ir = amrex::min(int(r / width), nr - 1);
                const std::size_t at = (std::size_t(side > 0 ? 0 : 1) * nz + iz) * nr + ir;
                HostDevice::Atomic::Add(&bin[at], double(taken(i,j,k,0)));
                HostDevice::Atomic::Add(&bin[n + at], double(taken(i,j,k,1)));
                HostDevice::Atomic::Add(&bin[2*n + at], double(a * h * h));
            });
        }
        Gpu::streamSynchronize();
        L.heat.setVal(0);
    }
    std::vector<double> add(m_bins.size());
    Gpu::copy(Gpu::deviceToHost, fresh.begin(), fresh.end(), add.begin());
    for (std::size_t m = 0; m < m_bins.size(); ++m) { m_bins[m] = m < 2 * n ? m_bins[m] + add[m] : add[m]; }
}

// Heat the walls took since the start, by part and 1 mm bin, and the size of each chamber.
void Solver::write_heat ()
{
    if (!m_rec.on) { return; }
    bank_heat();
    const std::size_t n = m_bins.size() / 3;
    const std::string path = m_out + "/wall_heat.csv";
    {
        std::ofstream f(path + ".tmp", std::ios::binary);
        f << std::setprecision(8) << "# wall_K=" << m_wall.cold << "\npart,z_m,r_m,area_m2,energy_J,h_J_per_K\n";
        for (std::size_t m = 0; m < n; ++m) {
            if (m_bins[2*n + m] <= 0 && m_bins[n + m] <= 0) { continue; }
            const std::size_t r = m % m_bin_r, z = m / m_bin_r % m_bin_z;
            f << (m / m_bin_r / m_bin_z ? "can," : "barrel,") << geom[0].ProbLo(2) + (z + 0.5) * BIN << ',' << (r + 0.5) * BIN << ','
              << m_bins[2*n + m] << ',' << m_bins[m] << ',' << m_bins[n + m] << '\n';
        }
        check_written(f, path + ".tmp");
    }
    move_path(path + ".tmp", path);
    if (m_rec.names.empty()) { return; }
    std::ofstream f(m_out + "/chambers.json", std::ios::binary);
    f << std::setprecision(8) << "{\"wall_K\": " << m_wall.cold << ", \"radius_m\": " << m_rec.r << ", \"chambers\": [";
    for (std::size_t c = 0; c < m_rec.names.size(); ++c) {
        double area = 0;
        for (std::size_t m = n / 2; m < n; ++m) {
            const double z = geom[0].ProbLo(2) + (m / m_bin_r % m_bin_z + 0.5) * BIN;
            if (z >= m_rec.edges[c] && z < m_rec.edges[c+1] && (m % m_bin_r + 0.5) * BIN < m_rec.r) { area += m_bins[2*n + m]; }
        }
        f << (c ? ", " : "") << "{\"name\": \"" << m_rec.names[c] << "\", \"z0_m\": " << m_rec.edges[c] << ", \"z1_m\": " << m_rec.edges[c+1]
          << ", \"probe_m\": [" << m_rec.spots[c][0] << ", " << m_rec.spots[c][1] << ", " << m_rec.spots[c][2] << ']'
          << ", \"wall_area_m2\": " << area << '}';
    }
    f << "]}\n";
    check_written(f, m_out + "/chambers.json");
}
