#include "Solver.H"
#include "Kernels.H"
#include <AMReX_FillPatchUtil.H>
#include <AMReX_MultiFabUtil.H>
#include <AMReX_ParReduce.H>
#include <AMReX_ParmParse.H>
#include <AMReX_Reduce.H>
#include <AMReX_Utility.H>
#include <algorithm>
#include <cmath>
#include <filesystem>
#include <map>
#include <set>

using namespace amrex;

namespace mixing {
// The open neighbour that takes over what a closed cell holds: the one ahead of the bullet, else the roomiest.
// Faces count as -x, +x, -y, +y, -z, +z; -1 means there is none.
AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
int heir (Array4<int const> const& msk, Array4<Real const> const& v1, Array4<Real const> const& far, IntVect const& iv) noexcept
{
    int best = -1;
    Real most = 0;
    for (int q = 5; q >= 0; --q) {
        IntVect o = iv;
        o[q/2] += q % 2 ? 1 : -1;
        const Real v = msk(o) ? v1(o) : far(o);
        if (v > most) { most = v; best = q; }
        if (q == 5 && best == 5) { break; }
    }
    return best;
}

// Turbulent stress, heat, gas and k-epsilon transport through the face between il and ir.
AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
void add_mixing (Array4<Real const> const& q, Array4<Real const> const& t, IntVect const& il, IntVect const& ir,
                 int d, Real dx, Real dt, Turb const& turb, Real* f) noexcept
{
    const Real rl = q(il,QRHO), rr = q(ir,QRHO);
    // In one step the thinner cell can't pass on more than it holds, counting six faces, the Prandtl number and h/e.
    const Real mu = amrex::min(Real(0.5) * (t(il,9) + t(ir,9)) * 2 * rl * rr / (rl + rr), amrex::min(rl, rr) * dx * dx / (12 * dt));
    Real g[3][3];
    for (int m = 0; m < 3; ++m) {
        for (int e = 0; e < 3; ++e) { g[m][e] = Real(0.5) * (t(il,3*m+e) + t(ir,3*m+e)); }
        g[m][d] = (q(ir,QU+m) - q(il,QU+m)) / dx;
    }
    const Real div = g[0][0] + g[1][1] + g[2][2];
    Real work = 0;
    for (int m = 0; m < 3; ++m) {
        const Real tau = mu * (g[m][d] + g[d][m] - (m == d ? Real(2.0 / 3.0) * div : Real(0)));
        f[UMX+m] -= tau;
        work += tau * Real(0.5) * (q(il,QU+m) + q(ir,QU+m));
    }
    const Real a = mu / dx, fk = a / turb.sigma_k * (q(ir,QK) - q(il,QK));
    f[UE] -= work + a / turb.prandtl * (t(ir,10) - t(il,10)) + fk;
    f[UY] -= a / turb.schmidt * (q(ir,QY) - q(il,QY));
    f[UA] -= a / turb.schmidt * (q(ir,QA) - q(il,QA));
    f[UK] -= fk;
    f[UEPS] -= a / turb.sigma_e * (q(ir,QEPS) - q(il,QEPS));
}

}

using mixing::add_mixing;
using mixing::heir;

// A hand-off profile along the barrel, with the columns of one table.
struct Profile {
    Real const *x, *p, *T, *u;
    int n;
    AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
    Real at (Real const* y, Real q) const noexcept {
        if (q <= x[0]) { return y[0]; }
        if (q >= x[n-1]) { return y[n-1]; }
        int lo = 0, hi = n - 1;
        while (hi - lo > 1) {
            const int mid = (lo + hi) / 2;
            if (x[mid] <= q) { lo = mid; } else { hi = mid; }
        }
        return y[lo] + (y[lo+1] - y[lo]) * (q - x[lo]) / (x[lo+1] - x[lo]);
    }
};

AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
bool wants_finer (Solver::Zone const* zone, int n, int lev, GpuArray<Real, 3> const& plo, GpuArray<Real, 3> const& dx,
                  int i, int j, int k) noexcept
{
    const Real x = plo[0] + (i + Real(0.5)) * dx[0], y = plo[1] + (j + Real(0.5)) * dx[1], z = plo[2] + (k + Real(0.5)) * dx[2];
    for (int m = 0; m < n; ++m) {
        if (zone[m].level > lev && zone[m].shape.contains(x, y, z, Real(0.5) * dx[0])) { return true; }
    }
    return false;
}

Shape Shape::parse (std::string const& prefix)
{
    ParmParse pp(prefix);
    Shape s;
    std::vector<Real> v;
    if (pp.queryarr("box", v)) { s.kind = Box; AMREX_ALWAYS_ASSERT(v.size() == 6); }
    else if (pp.queryarr("cyl", v)) { s.kind = Cyl; AMREX_ALWAYS_ASSERT(v.size() == 3 || v.size() == 4); }
    else if (pp.queryarr("sphere", v)) { s.kind = Sphere; AMREX_ALWAYS_ASSERT(v.size() == 4); }
    else { amrex::Abort(prefix + ": needs box, cyl or sphere"); }
    s.n = int(v.size());
    std::copy(v.begin(), v.end(), s.v.begin());
    return s;
}

namespace {

int choice (std::string const& key, std::string const& value, std::vector<std::string> const& options)
{
    const auto at = std::find(options.begin(), options.end(), value);
    if (at == options.end()) {
        std::string all;
        for (auto const& o : options) { all += (all.empty() ? "" : ", ") + o; }
        amrex::Abort(key + ": unknown value " + value + "; use one of " + all);
    }
    return int(at - options.begin());
}

// AMReX ignores a key nothing reads, so a misspelled one would silently leave its default in place.
void check_keys ()
{
    using Names = std::set<std::string>;
    const std::map<std::string, Names> known{
        {"run", {"stop_time", "max_step", "cfl", "slice_dt", "slice_dt_late", "slice_switch", "diag_int", "plane_z", "wall_limit_s", "out",
                 "rho_min", "p_min", "checkpoint_wall_s", "restart", "debug_cells", "trial", "flux", "limiter", "scheme"}},
        {"field", {"box", "level", "dt", "dt_late", "switch_time", "wide_box", "wide_level", "gas", "wall_level"}},
        {"gas", {"gamma_air", "R_air", "gamma_gas", "R_gas", "b_gas", "p_ambient", "T_ambient", "Y_ambient"}},
        {"bc", {"lo", "hi"}},
        {"solid", {"stl", "stl_scale", "tubes", "spheres"}},
        {"wall", {"friction", "viscosity", "temperature"}},
        {"rifling", {"on", "twist", "depth", "radius", "z0", "z1"}},
        {"record", {"on", "dt", "radius", "rear", "front", "chambers", "edges"}},
        {"surface", {"radius", "z0", "z1", "spacing", "dt"}},
        {"bullet", {"handoff", "muzzle_z", "outline_s", "outline_r", "t", "z", "v", "spin_rad_per_s", "mass", "free", "spin"}},
        {"turb", {"model", "c_mu", "c1", "c2", "prandtl", "schmidt", "sarkar", "a1", "hot", "k0", "nut0", "intensity", "length", "widest"}},
        {"inflow", {"p", "T", "Y", "A", "w", "radius"}},
        {"refine", {"zones", "drop_z"}},
        {"init", {"regions"}},
    };
    // Keys with a name of the user's own in the middle, such as refine.can.level.
    const std::map<std::string, Names> named{
        {"record", {"at"}},
        {"refine", {"box", "cyl", "sphere", "level", "until_exit"}},
        {"init", {"box", "cyl", "sphere", "p", "T", "rho", "Y", "A", "u", "v", "w", "w0", "w1"}},
    };
    Names shapes;
    for (char const* list : {"tubes", "spheres"}) {
        std::vector<std::string> names;
        ParmParse("solid").queryarr(list, names);
        shapes.insert(names.begin(), names.end());
    }
    std::string bad;
    for (auto const& [prefix, keys] : known) {
        for (auto const& entry : ParmParse::getEntries(prefix)) {
            const std::string key = entry.substr(prefix.size() + 1);
            const auto dot = key.rfind('.');
            const auto own = named.find(prefix);
            const bool fine = keys.count(key) || (prefix == "solid" && shapes.count(key))
                || (dot != std::string::npos && own != named.end() && own->second.count(key.substr(dot + 1)));
            if (!fine) { bad += " " + entry; }
        }
    }
    if (!bad.empty()) { amrex::Abort("unknown settings:" + bad); }
}

}

Solver::Solver ()
{
    check_keys();
    m_lev.resize(max_level + 1);
    {
        ParmParse pp("run");
        pp.get("stop_time", m_stop);
        pp.query("max_step", m_max_step);
        pp.query("cfl", m_cfl);
        pp.query("slice_dt", m_slice_dt);
        m_slice_late = m_slice_dt;
        pp.query("slice_dt_late", m_slice_late);
        pp.query("slice_switch", m_slice_switch);
        pp.query("diag_int", m_diag_int);
        pp.query("plane_z", m_plane_z);
        pp.query("wall_limit_s", m_wall_limit);
        pp.query("out", m_out);
        pp.query("rho_min", m_rho_min);
        pp.query("p_min", m_p_min);
        pp.query("checkpoint_wall_s", m_chk_wall);
        pp.query("restart", m_restart);
        pp.query("debug_cells", m_debug);
        pp.query("trial", m_trial);
        std::string lim = "vanleer", scheme = "hancock", flux = "hybrid";
        pp.query("flux", flux);
        m_flux = choice("run.flux", flux, {"hybrid", "hllc", "hll"});
        pp.query("limiter", lim);
        pp.query("scheme", scheme);
        const int limiters[] = {LIM_NONE, LIM_MINMOD, LIM_VANLEER};
        m_limiter = limiters[choice("run.limiter", lim, {"none", "minmod", "vanleer"})];
        m_rk2 = choice("run.scheme", scheme, {"hancock", "rk2"}) == 1;
    }
    {
        ParmParse pp("field");
        if (pp.queryarr("box", m_field_box)) {
            AMREX_ALWAYS_ASSERT(m_field_box.size() == 6);
            m_field_level = max_level;
            pp.query("level", m_field_level);
            pp.query("dt", m_field_dt);
            pp.query("dt_late", m_field_dt_late);
            pp.query("switch_time", m_field_switch);
            pp.query("gas", m_field_gas);
            m_wall_level = max_level;
            pp.query("wall_level", m_wall_level);
        }
        if (pp.queryarr("wide_box", m_wide_box)) {
            AMREX_ALWAYS_ASSERT(m_wide_box.size() == 6 && !m_field_box.empty());
            pp.query("wide_level", m_wide_level);
        }
    }
    {
        ParmParse pp("gas");
        pp.query("gamma_air", m_eos.gamma_air);
        pp.query("R_air", m_eos.R_air);
        pp.query("gamma_gas", m_eos.gamma_gas);
        pp.query("R_gas", m_eos.R_gas);
        pp.query("b_gas", m_eos.b_gas);
        pp.query("p_ambient", m_p0);
        pp.query("T_ambient", m_T0);
        pp.query("Y_ambient", m_Y0);
    }
    {
        ParmParse pp("bc");
        std::vector<std::string> lo{"ambient", "ambient", "ambient"}, hi = lo;
        pp.queryarr("lo", lo);
        pp.queryarr("hi", hi);
        if (lo.size() != 3 || hi.size() != 3) { amrex::Abort("bc.lo and bc.hi need three values each"); }
        for (auto const& type : lo) { choice("bc.lo", type, {"ambient", "wall", "outflow", "inflow"}); }
        for (auto const& type : hi) { choice("bc.hi", type, {"ambient", "wall", "outflow", "inflow"}); }
        for (int d = 0; d < 3; ++d) { m_bc_lo[d] = lo[d]; m_bc_hi[d] = hi[d]; }
    }
    {
        ParmParse pp("solid");
        std::vector<std::string> stl, tubes, spheres;
        Real scale = 1e-3;
        pp.query("stl_scale", scale);
        pp.queryarr("stl", stl);
        for (auto const& f : stl) { m_solid.add_stl(f, scale); }
        pp.queryarr("tubes", tubes);
        for (auto const& n : tubes) {
            std::vector<Real> v;
            pp.getarr(n.c_str(), v);
            m_solid.add_tube(v[0], v[1], v[2], v[3]);
        }
        pp.queryarr("spheres", spheres);
        for (auto const& n : spheres) {
            std::vector<Real> v;
            pp.getarr(n.c_str(), v);
            m_solid.add_sphere(v[0], v[1], v[2], v[3]);
        }
    }
    {
        ParmParse pp("wall");
        pp.query("friction", m_wall.on);
        pp.query("viscosity", m_wall.mu);
        pp.query("temperature", m_wall.cold);
    }
    {
        // A bore without a hand-off gives these itself.
        ParmParse pp("rifling");
        pp.query("twist", m_rifling.twist);
        pp.query("depth", m_rifling.depth);
        pp.query("radius", m_rifling.radius);
        pp.query("z0", m_rifling.z0);
        pp.query("z1", m_rifling.z1);
    }
    {
        ParmParse pp("record");
        pp.query("on", m_rec.on);
        pp.query("dt", m_rec.dt);
        pp.query("radius", m_rec.r);
        m_rec.can = pp.query("rear", m_rec.z0);
        m_rec.front = m_plane_z;
        pp.query("front", m_rec.front);
        if (m_rec.can && !(m_rec.front > m_rec.z0 && m_rec.front <= m_plane_z)) { amrex::Abort("record.front must lie between record.rear and run.plane_z"); }
        pp.queryarr("chambers", m_rec.names);
        pp.queryarr("edges", m_rec.edges);
        if (!m_rec.names.empty() && m_rec.edges.size() != m_rec.names.size() + 1) { amrex::Abort("record.edges needs one more value than record.chambers"); }
        for (auto const& n : m_rec.names) {
            std::vector<Real> x;
            pp.getarr((n + ".at").c_str(), x);
            m_rec.spots.push_back({x.at(0), x.at(1), x.at(2)});
        }
        if (m_rec.on && !m_wall.on) { amrex::Abort("record.on needs wall.friction = 1"); }
    }
    {
        ParmParse pp("surface");
        if (pp.query("radius", m_surf_r)) {
            pp.get("z0", m_surf_z0);
            pp.get("z1", m_surf_z1);
            pp.query("spacing", m_surf_h);
            pp.query("dt", m_surf_dt);
        }
    }
    {
        ParmParse pp("bullet");
        std::string file;
        if (pp.query("handoff", file)) {
            pp.get("muzzle_z", m_muzzle_z);
            read_handoff(file);
        } else if (pp.contains("outline_s")) {
            std::vector<double> s, r, t, z, v;
            pp.getarr("outline_s", s);
            pp.getarr("outline_r", r);
            pp.getarr("t", t);
            pp.getarr("z", z);
            pp.getarr("v", v);
            m_bullet.set_outline(s, r);
            m_bullet.t = t; m_bullet.z = z; m_bullet.v = v;
            pp.query("spin_rad_per_s", m_bullet.extra_spin);
            pp.query("mass", m_bullet.mass);
        }
        pp.query("free", m_bullet.free);
        if (m_bullet.free && !(m_bullet.active && m_bullet.mass > 0)) { amrex::Abort("bullet.free needs a bullet with a mass"); }
    }
    {
        ParmParse pp("turb");
        std::string model = "none";
        pp.query("model", model);
        if (model != "none" && model != "ke") { amrex::Abort("turb.model must be none or ke"); }
        m_turb.on = model == "ke";
        pp.query("c_mu", m_turb.c_mu);
        pp.query("c1", m_turb.c1);
        pp.query("c2", m_turb.c2);
        pp.query("prandtl", m_turb.prandtl);
        pp.query("schmidt", m_turb.schmidt);
        pp.query("sarkar", m_turb.sarkar);
        pp.query("a1", m_turb.a1);
        pp.query("hot", m_turb.hot);
        pp.query("k0", m_turb.k0);
        pp.query("nut0", m_turb.nut0);
        pp.query("intensity", m_turb.intensity);
        pp.query("length", m_turb.length);
        pp.query("widest", m_turb.widest);
    }
    Real q[NPRIM] = {m_eos.rho_pT(m_p0, m_T0, m_Y0), 0, 0, 0, m_p0, m_Y0, 0, 0, 1 - m_Y0};
    m_turb.seed(q);
    prim_to_cons(q, m_amb.data(), m_eos);
    {
        ParmParse pp("inflow");
        Real T = m_T0;
        pp.query("p", q[QP]);
        pp.query("T", T);
        pp.query("Y", q[QY]);
        q[QA] = 0;
        pp.query("A", q[QA]);
        pp.query("w", q[QW]);
        pp.query("radius", m_inflow_r);
        q[QRHO] = m_eos.rho_pT(q[QP], T, q[QY]);
        m_turb.seed(q);
        prim_to_cons(q, m_inflow.data(), m_eos);
    }
    {
        ParmParse pp("refine");
        std::vector<std::string> names;
        pp.queryarr("zones", names);
        pp.query("drop_z", m_drop_z);
        for (auto const& n : names) {
            int level = 0;
            ParmParse("refine." + n).get("level", level);
            bool until_exit = false;
            ParmParse("refine." + n).query("until_exit", until_exit);
            m_zones.push_back({Shape::parse("refine." + n), level, until_exit});
        }
    }
    {
        ParmParse pp("init");
        std::vector<std::string> names;
        pp.queryarr("regions", names);
        for (auto const& n : names) {
            ParmParse r("init." + n);
            // Gas put there on purpose is the shot's, not outside air, unless the region says so.
            Region g{Shape::parse("init." + n), m_p0, 0, 0, 0, 0, 0, m_Y0, 0};
            r.query("p", g.p);
            r.query("Y", g.Y);
            r.query("A", g.A);
            Real T = m_T0;
            r.query("T", T);
            if (!r.query("rho", g.rho)) { g.rho = m_eos.rho_pT(g.p, T, g.Y); }
            r.query("u", g.u);
            r.query("v", g.v);
            if (r.query("w", g.w0)) { g.w1 = g.w0; }
            r.query("w0", g.w0);
            r.query("w1", g.w1);
            m_regions.push_back(g);
        }
    }
    {
        ParmParse pp("probe");
        std::vector<std::string> names;
        pp.queryarr("names", names);
        for (auto const& n : names) {
            std::vector<Real> x;
            pp.getarr(n.c_str(), x);
            Probe p;
            p.name = n;
            p.x = RealVect(x[0], x[1], x[2]);
            m_probes.push_back(p);
        }
    }
}

void Solver::read_handoff (std::string const& path)
{
    m_handoff = Json::parse_file(path);
    m_has_handoff = true;
    auto const& h = m_handoff;
    AMREX_ALWAYS_ASSERT_WITH_MESSAGE(h["schema_version"].num() == 1 || h["schema_version"].num() == 2, "handoff.json: unsupported schema_version");
    m_eos.gamma_gas = h["gas"]["gamma"].num();
    m_eos.R_gas = h["gas"]["R_J_per_kgK"].num();
    m_eos.b_gas = h["gas"]["covolume_m3_per_kg"].num();
    m_eos.gamma_air = h["air"]["gamma"].num();
    m_eos.R_air = h["air"]["R_J_per_kgK"].num();
    m_p0 = h["air"]["p_Pa"].num();
    m_T0 = h["air"]["T_K"].num();
    m_Y0 = 0;
    m_bore_r = 0.5 * h["barrel"]["bore_diameter_m"].num();

    std::vector<double> s, r;
    for (auto const& pt : h["bullet"]["outline_m"].arr) { s.push_back(pt.nums().at(0)); r.push_back(pt.nums().at(1)); }
    // The bullet is engraved into the rifling, so its bearing surface has to seal a smooth bore.
    const double rmax = *std::max_element(r.begin(), r.end());
    if (rmax < m_bore_r) { amrex::Abort("handoff.json: the bullet is smaller than the bore, so it cannot seal it"); }
    m_bullet.set_outline(s, r);
    m_bullet.mass = h["bullet"]["mass_kg"].num();
    // The STL's smooth bore can be anything up to the bullet's own diameter.
    m_bore_r = rmax;
    const double t0 = h["handoff"]["t_s"].num();
    m_bullet.t = h["motion"]["t_s"].nums();
    m_bullet.z = h["motion"]["x_base_m"].nums();
    m_bullet.v = h["motion"]["v_m_per_s"].nums();
    for (auto& t : m_bullet.t) { t -= t0; }
    for (auto& z : m_bullet.z) { z += m_muzzle_z; }
    // Without friction the gas can't feel the bullet turn.
    bool spin = m_wall.on;
    ParmParse("bullet").query("spin", spin);
    if (spin) {
        if (h["schema_version"].num() < 2) { amrex::Abort("handoff.json has no rifling twist; write it again, or set bullet.spin = 0"); }
        const double pitch = h["barrel"]["twist_m_per_turn"].num();
        std::string const& way = h["barrel"]["twist_direction"].str;
        if (pitch <= 0 || (way != "right" && way != "left")) { amrex::Abort("handoff.json: bad rifling twist"); }
        m_bullet.twist = (way == "right" ? 2 : -2) * M_PI / pitch;
        bool grooves = false;
        ParmParse("rifling").query("on", grooves);
        if (grooves) {
            const double groove = h["barrel"]["groove_diameter_m"].num(), bore = h["barrel"]["bore_diameter_m"].num();
            if (groove <= bore) { amrex::Abort("handoff.json: the grooves must be wider than the bore"); }
            m_rifling = {Real(m_bullet.twist), Real((groove - bore) / 2), Real(groove / 2), Real(-1e30), m_muzzle_z};
        }
    }
}

Gpu::DeviceVector<Solver::Zone> Solver::active_zones () const
{
    std::vector<Zone> kept;
    for (auto const& z : m_zones) { if (!(m_dropped && z.until_exit)) { kept.push_back(z); } }
    return to_device(kept);
}

void Solver::ErrorEst (int lev, TagBoxArray& tags, Real, int)
{
    auto const dx = geom[lev].CellSizeArray();
    auto const plo = geom[lev].ProbLoArray();
    auto const zones = active_zones();
    auto const* zone = zones.data();
    const int nzone = int(zones.size());
    for (MFIter mfi(tags); mfi.isValid(); ++mfi) {
        auto const& t = tags[mfi].array();
        ParallelFor(mfi.validbox(), [=] AMREX_GPU_DEVICE (int i, int j, int k) {
            if (wants_finer(zone, nzone, lev, plo, dx, i, j, k)) { t(i,j,k) = TagBox::SET; }
        });
    }
}

void Solver::check_zones ()
{
    auto const zones = active_zones();
    auto const* zone = zones.data();
    const int nzone = int(zones.size());
    for (int lev = 0; lev <= finest_level && lev < max_level; ++lev) {
        auto const dx = geom[lev].CellSizeArray();
        auto const plo = geom[lev].ProbLoArray();
        Long missed = 0;
        for (MFIter mfi(m_lev[lev].mask); mfi.isValid(); ++mfi) {
            auto const& msk = m_lev[lev].mask[mfi].const_array();
            ReduceOps<ReduceOpSum> op;
            ReduceData<Long> data(op);
            op.eval(mfi.validbox(), data, [=] AMREX_GPU_DEVICE (int i, int j, int k) -> GpuTuple<Long> {
                return { Long(msk(i,j,k) && wants_finer(zone, nzone, lev, plo, dx, i, j, k)) };
            });
            missed += amrex::get<0>(data.value(op));
        }
        if (missed > 0) {
            amrex::Abort("refinement zones: " + std::to_string(missed) + " cells at level " + std::to_string(lev)
                         + " should be finer; raise amr.max_grid_iterations");
        }
    }
}

void Solver::MakeNewLevelFromScratch (int lev, Real, BoxArray const& ba, DistributionMapping const& dm)
{
    auto& L = m_lev[lev];
    L.U.define(ba, dm, NCONS, 2);
    L.Q.define(ba, dm, NCONS, 3);
    L.give.define(ba, dm, NCONS + 1, 1);
    L.give.setVal(0);
    L.far.define(ba, dm, 1, 4);
    L.far.setVal(0);
    L.V0.define(ba, dm, 1, 4);
    L.V1.define(ba, dm, 1, 4);
    L.N.define(ba, dm, 1, 2);
    if (m_turb.on || m_wall.on) { L.rate.define(ba, dm, m_wall.on ? 5 : 3, 0); L.rate.setVal(0); L.rate.setVal(1, 2, 1); }
    if (m_rec.on) {
        L.heat.define(ba, dm, 2, 0);
        L.heat.setVal(0);
        L.who.define(ba, dm, 1, 1);
        L.who.setVal(0);
    }
    L.mask.define(ba, dm, 1, 4);
    L.nb.define(ba, dm, 1, 3);
    L.cut.define(ba, dm);
    L.active.define(ba, dm);
    for (int d = 0; d < 3; ++d) {
        const BoxArray fba = amrex::convert(ba, IntVect::TheDimensionVector(d));
        L.ap[d].define(fba, dm, 1, 4);
        L.ap[d].setVal(0);
        L.flux[d].define(fba, dm, NCONS, 0);
        L.flux[d].setVal(0);
    }
    for (int m = 0; m < NCONS; ++m) { L.U.setVal(m_amb[m], m, 1, 2); }
    L.Q.setVal(0);
    L.N.setVal(1);
    L.nb.setVal(0);
}

void Solver::build_geometry ()
{
    build_masks();
    check_zones();
    for (int lev = 0; lev <= finest_level; ++lev) { build_static_geometry(lev); }
    if (m_bullet.active) {
        for (int lev = 0; lev <= finest_level; ++lev) { move_geometry(lev, m_time, m_time); }
        m_still = true;
    }
    sync_apertures();
    share_volumes();
    for (int lev = 0; lev <= finest_level; ++lev) {
        for (MFIter mfi(m_lev[lev].U); mfi.isValid(); ++mfi) {
            build_neighborhoods(lev, mfi.index(), amrex::grow(mfi.validbox(), 4));
        }
    }
}

void Solver::init ()
{
    m_dropped = m_restart && checkpoint_dropped();
    MakeNewGrids(0.0);
    if (m_restart) {
        open_records();
        read_checkpoint();
    }
    build_geometry();
    amrex::Print() << m_solid.check();
    amrex::Print() << "precision: " << (sizeof(Real) == 8 ? "double" : "single") << "\n";
    amrex::Print() << "wall friction: " << (m_wall.on ? "on, smooth walls" : "off") << "\n";
    amrex::Print() << "wall heat: ";
    if (m_wall.on && m_wall.cold > 0) { amrex::Print() << "on, walls at " << m_wall.cold << " K\n"; }
    else { amrex::Print() << "off\n"; }
    amrex::Print() << "rifling: ";
    if (m_wall.on && m_rifling.depth > 0) { amrex::Print() << m_rifling.depth * 1e3 << " mm deep, one turn in " << std::abs(2 * M_PI / m_rifling.twist) * 1e3 << " mm\n"; }
    else { amrex::Print() << "off, smooth bore\n"; }
    if (m_bullet.active) {
        const double out = m_bullet.spin(m_bullet.t.back());
        amrex::Print() << "bullet spin: ";
        if (out == 0) { amrex::Print() << "off\n"; }
        else { amrex::Print() << std::abs(out) << " rad/s at the muzzle, " << (out > 0 ? "right" : "left") << "-hand\n"; }
        amrex::Print() << "bullet after the muzzle: " << (m_bullet.free ? "moved by the gas" : "constant speed") << "\n";
    }
    if (m_debug) { list_stranded(); }
    if (!m_restart) { init_state(); }
    average_down();
    locate_probes();

    m_probe_file.precision(9);
    m_diag_file.precision(15);
    if (!m_restart) {
        std::filesystem::create_directories(m_out);
        // The files a checkpoint from an earlier run belongs to are about to be overwritten.
        clear_checkpoints();
        m_probe_file.open(m_out + "/probes.csv");
        m_probe_file << "t_s";
        for (auto const& p : m_probes) { m_probe_file << ",p_" << p.name << ",T_" << p.name; }
        m_probe_file << "\n";
        m_diag_file.open(m_out + "/diag.csv");
        m_diag_file << "step,t_s,dt_s,mass_kg,energy_J,mz_Ns,gas_kg,mass_above_plane_kg,p_max_Pa,p_min_Pa,rho_min,T_max_K,speed_max,bullet_base_m,fixes,plane_flow_kg_per_s,bullet_speed_m_per_s,bullet_push_N"
                    << (m_wall.on ? ",bullet_friction_N,bullet_torque_Nm,wall_friction_N,bullet_heat_W,wall_heat_W" : "") << ",outside_air_kg\n";
    }

    build_surface();
    if (!m_restart) { open_records(); }
    long cells = 0;
    for (int lev = 0; lev <= finest_level; ++lev) {
        cells += boxArray(lev).numPts();
        amrex::Print() << "level " << lev << ": dx " << geom[lev].CellSize(0) * 1e3 << " mm, "
                       << boxArray(lev).numPts() << " cells, " << boxArray(lev).size() << " boxes\n";
    }
    amrex::Print() << "total cells " << cells << "\n";
    const Totals t = totals();
    amrex::Print() << "initial mass " << t.mass << " kg, propellant gas " << t.gas << " kg\n";
    if (m_has_handoff) {
        const double want = m_handoff["handoff"]["gas_mass_kg"].num();
        amrex::Print() << "hand-off gas mass " << want << " kg\n";
        // A domain that cuts the barrel short can't hold all of it.
        const double barrel = m_handoff["barrel"]["barrel_length_m"].num();
        const bool whole = geom[0].ProbLo(2) < m_muzzle_z - barrel;
        const double off = t.gas / want - 1;
        // Half a 1 mm cell at the bullet's base counts for more in a short column of gas.
        const double most = 0.02 + 0.0005 / (barrel + m_handoff["handoff"]["x_base_m"].num());
        if (!m_restart && whole && std::abs(off) > most) {
            amrex::Abort("the barrel doesn't fit the hand-off: it holds " + std::to_string(std::abs(100 * off)) + "% too "
                         + (off > 0 ? "much" : "little") + " gas. Run ssim geometry prep again with this load");
        }
    }
}

void Solver::drop_zones ()
{
    const double before = totals().mass;
    bank_heat();
    std::vector<MultiFab> U(finest_level + 1), rate(finest_level + 1);
    for (int lev = 0; lev <= finest_level; ++lev) {
        U[lev] = std::move(m_lev[lev].U);
        rate[lev] = std::move(m_lev[lev].rate);
    }
    m_lev = std::vector<Level>(max_level + 1);
    m_dropped = true;
    MakeNewGrids(m_time);
    m_lev[0].U.ParallelCopy(U[0], 0, 0, NCONS);
    for (int lev = 1; lev <= finest_level; ++lev) {
        // Clustering may refine a few cells that were coarse before; they start from their coarse cell.
        auto& F = m_lev[lev].U;
        MultiFab coarse(amrex::coarsen(F.boxArray(), refRatio(lev-1)), F.DistributionMap(), NCONS, 0);
        coarse.ParallelCopy(m_lev[lev-1].U, 0, 0, NCONS);
        for (MFIter mfi(F); mfi.isValid(); ++mfi) {
            auto const& f = F[mfi].array();
            auto const& c = coarse[mfi].const_array();
            ParallelFor(mfi.validbox(), NCONS, [=] AMREX_GPU_DEVICE (int i, int j, int k, int m) {
                f(i,j,k,m) = c(amrex::coarsen(IntVect(i, j, k), 2), m);
            });
        }
        if (lev < int(U.size())) { F.ParallelCopy(U[lev], 0, 0, NCONS); }
    }
    for (int lev = 0; m_turb.on && lev <= finest_level && lev < int(rate.size()); ++lev) {
        m_lev[lev].rate.ParallelCopy(rate[lev], 0, 0, 3);
    }
    build_geometry();
    average_down();
    locate_probes();
    locate_surface();
    amrex::Print() << "bullet out at step " << m_step << ", t " << m_time * 1e3 << " ms: finest level is now " << finest_level
                   << ", mass changed by " << totals().mass / before - 1 << "\n";
}

void Solver::init_state ()
{
    std::vector<double> table[8];
    double base = 0, breech = 0, widest = m_bore_r;
    if (m_has_handoff) {
        char const* columns[4] = {"x_m", "p_Pa", "T_K", "u_m_per_s"};
        for (int c = 0; c < 4; ++c) {
            table[c] = m_handoff["behind"][columns[c]].nums();
            table[4 + c] = m_handoff["ahead"][columns[c]].nums();
        }
        base = m_handoff["handoff"]["x_base_m"].num();
        breech = -m_handoff["barrel"]["barrel_length_m"].num();
        // A rifle's chamber is wider than its bore.
        for (double area : m_handoff["behind"]["area_m2"].nums()) { widest = std::max(widest, std::sqrt(area / M_PI)); }
    }
    Gpu::DeviceVector<Real> columns[8];
    for (int c = 0; c < 8; ++c) { columns[c] = to_device(std::vector<Real>(table[c].begin(), table[c].end())); }
    const Profile behind{columns[0].data(), columns[1].data(), columns[2].data(), columns[3].data(), int(columns[0].size())};
    const Profile ahead{columns[4].data(), columns[5].data(), columns[6].data(), columns[7].data(), int(columns[4].size())};
    auto const regions = to_device(m_regions);
    auto const* region = regions.data();
    const int nregion = int(regions.size());
    const Eos eos = m_eos;
    const Turb turb = m_turb;
    const bool handoff = m_has_handoff;
    const Real muzzle = m_muzzle_z;
    const Real front = base + 0.5 * m_bullet.length, back = base, far = breech;
    for (int lev = 0; lev <= finest_level; ++lev) {
        auto& L = m_lev[lev];
        auto const dx = geom[lev].CellSizeArray();
        auto const plo = geom[lev].ProbLoArray();
        // Cut cells on the bore wall can have their centre outside the bore.
        const Real rb = widest + 0.87 * dx[0];
        const CanCells can = can_cells(lev, m_plane_z);
        for (MFIter mfi(L.U); mfi.isValid(); ++mfi) {
            auto const& U = L.U[mfi].array();
            auto const& V = L.V1[mfi].const_array();
            ParallelFor(mfi.validbox(), [=] AMREX_GPU_DEVICE (int i, int j, int k) {
                if (V(i,j,k) <= 0) { return; }
                const Real x = plo[0] + (i + Real(0.5)) * dx[0], y = plo[1] + (j + Real(0.5)) * dx[1], z = plo[2] + (k + Real(0.5)) * dx[2];
                Real q[NPRIM];
                bool set = false, dyed = !can(i, j, k);
                for (int n = 0; n < nregion; ++n) {
                    auto const& g = region[n];
                    if (!g.shape.contains(x, y, z)) { continue; }
                    Real w = g.w0;
                    if (g.w1 != g.w0) { w += (g.w1 - g.w0) * (z - g.shape.v[1]) / (g.shape.v[2] - g.shape.v[1]); }
                    const Real s[NPRIM] = {g.rho, g.u, g.v, w, g.p, g.Y, 0, 0, g.A};
                    for (int m = 0; m < NPRIM; ++m) { q[m] = s[m]; }
                    set = true;
                }
                if (handoff && std::hypot(x, y) < rb) {
                    const Real xm = z - muzzle;
                    // Air in the barrel didn't begin outside, whether or not the hand-off says how it moves.
                    dyed = dyed && !(xm > far && xm < 0);
                    if (xm > far && xm < front) {
                        const Real p = behind.at(behind.p, xm), T = behind.at(behind.T, xm);
                        const Real s[NPRIM] = {eos.rho_pT(p, T, 1), 0, 0, behind.at(behind.u, xm), p, 1, 0, 0, 0};
                        for (int m = 0; m < NPRIM; ++m) { q[m] = s[m]; }
                        set = true;
                    } else if (ahead.n > 0 && xm > back && xm < 0) {
                        const Real p = ahead.at(ahead.p, xm), T = ahead.at(ahead.T, xm);
                        const Real s[NPRIM] = {eos.rho_pT(p, T, 0), 0, 0, ahead.at(ahead.u, xm), p, 0, 0, 0, 0};
                        for (int m = 0; m < NPRIM; ++m) { q[m] = s[m]; }
                        set = true;
                    }
                }
                if (set) {
                    Real u[NCONS];
                    turb.seed(q);
                    prim_to_cons(q, u, eos);
                    for (int m = 0; m < NCONS; ++m) { U(i,j,k,m) = u[m]; }
                }
                else if (!dyed) { U(i,j,k,UA) = 0; }
            });
        }
    }
}

void Solver::apply_bc (MultiFab& mf, Geometry const& g) const
{
    const Box dom = g.Domain();
#ifdef AMREX_USE_OMP
#pragma omp parallel if (Gpu::notInLaunchRegion())
#endif
    for (MFIter mfi(mf); mfi.isValid(); ++mfi) {
        const Box all = mf[mfi].box();
        auto const& U = mf[mfi].array();
        for (int d = 0; d < 3; ++d) {
            if (g.isPeriodic(d)) { continue; }
            for (int side = 0; side < 2; ++side) {
                const int edge = side ? dom.bigEnd(d) : dom.smallEnd(d);
                Box gb = all;
                if (side) { gb.setSmall(d, std::max(edge + 1, all.smallEnd(d))); }
                else { gb.setBig(d, std::min(edge - 1, all.bigEnd(d))); }
                if (gb.isEmpty()) { continue; }
                std::string const& type = side ? m_bc_hi[d] : m_bc_lo[d];
                const int kind = type == "wall" ? 0 : type == "outflow" ? 1 : 2;
                auto const amb = m_amb, in = m_inflow;
                // A round inflow around the z axis; the rest of the face stays ambient.
                const Real r2 = type == "inflow" ? m_inflow_r * m_inflow_r : Real(-1);
                const Real x0 = g.ProbLo(0), y0 = g.ProbLo(1), hx = g.CellSize(0), hy = g.CellSize(1);
                ParallelFor(gb, NCONS, [=] AMREX_GPU_DEVICE (int i, int j, int k, int m) {
                    if (kind == 2) {
                        const Real x = x0 + (i + Real(0.5)) * hx, y = y0 + (j + Real(0.5)) * hy;
                        U(i,j,k,m) = x * x + y * y < r2 ? in[m] : amb[m];
                        return;
                    }
                    IntVect c(i, j, k);
                    c[d] = kind == 1 ? edge : 2 * edge + (side ? 1 : -1) - c[d];
                    const Real f = (kind == 0 && m == UMX + d) ? -1 : 1;
                    U(i,j,k,m) = f * U(c, m);
                });
            }
        }
    }
}

// A named type, because nvcc rejects a lambda as a template argument of AMReX's fill kernels.
struct LevelBC {
    Solver const* solver;
    int lev;
    void operator() (MultiFab& mf, int, int, IntVect const&, Real, int) const { solver->apply_bc(mf, solver->Geom(lev)); }
};

void Solver::fill_ghosts (int lev, MultiFab& U)
{
    if (lev == 0) {
        U.FillBoundary(geom[0].periodicity());
        apply_bc(U, geom[0]);
        return;
    }
    LevelBC cbc{this, lev - 1}, fbc{this, lev};
    Vector<BCRec> bcs(NCONS);
    for (auto& b : bcs) {
        for (int d = 0; d < 3; ++d) {
            const int t = geom[lev].isPeriodic(d) ? BCType::int_dir : BCType::ext_dir;
            b.setLo(d, t);
            b.setHi(d, t);
        }
    }
    amrex::FillPatchTwoLevels(U, Real(m_time), {&m_lev[lev-1].U}, {Real(m_time)}, {&U}, {Real(m_time)}, 0, 0, NCONS,
                              geom[lev-1], geom[lev], cbc, 0, fbc, 0, refRatio(lev-1), &cell_cons_interp, bcs, 0);
}

void Solver::compute_flux (int lev, Real dt, bool hancock)
{
    auto& L = m_lev[lev];
    auto const dx = geom[lev].CellSizeArray();
    const GpuArray<Real, 3> dtdx{dt / dx[0], dt / dx[1], dt / dx[2]};
    const Eos eos = m_eos;
    const int lim = m_limiter;
    const Real rmin = m_rho_min, pmin = m_p_min;
    const int flux = m_flux;
    const Turb turb = m_turb;
    const Wall wall = m_wall;
    const bool mixed = turb.on || wall.on;
#ifdef AMREX_USE_OMP
#pragma omp parallel if (Gpu::notInLaunchRegion())
#endif
    {
        FArrayBox qfab, sfab, tfab;
        for (MFIter mfi(L.U, MFItInfo().SetDynamic(true)); mfi.isValid(); ++mfi) {
            const Box bx = mfi.validbox(), b1 = amrex::grow(bx, 1), b2 = amrex::grow(bx, 2);
            const bool cut = L.cut[mfi];
            if (!L.active[mfi]) { continue; }
            // A shortcut for boxes inside a solid; on a GPU the test costs more than it saves.
            if (Gpu::notInLaunchRegion() && cut && L.V0[mfi].max<RunOn::Host>(b1) <= 0 && L.V1[mfi].max<RunOn::Host>(b1) <= 0) {
                for (int d = 0; d < 3; ++d) { L.flux[d][mfi].setVal<RunOn::Host>(0.0); }
                continue;
            }
            // The extra component is the total temperature.
            const int nq = NPRIM + int(mixed);
            qfab.resize(b2, nq);
            Elixir qhold = qfab.elixir();
            sfab.resize(b1, 4 * NPRIM + 1);
            Elixir shold = sfab.elixir();
            auto const& U = L.U[mfi].const_array();
            auto const& q = qfab.array();
            auto const& w = sfab.array(0);
            auto const& s = sfab.array(NPRIM);
            // How much of the flux is HLL: 1 in a strong shock, 0 away from any.
            auto const& shock = sfab.array(4 * NPRIM);
            auto const& v0 = L.V0[mfi].const_array();
            auto const& v1 = L.V1[mfi].const_array();
            GpuArray<Array4<Real const>, 3> ap{L.ap[0][mfi].const_array(), L.ap[1][mfi].const_array(), L.ap[2][mfi].const_array()};

            ParallelFor(b2, [=] AMREX_GPU_DEVICE (int i, int j, int k) {
                Real u[NCONS], p[NPRIM];
                for (int m = 0; m < NCONS; ++m) { u[m] = U(i,j,k,m); }
                cons_to_prim(u, p, eos, rmin, pmin);
                for (int m = 0; m < NPRIM; ++m) { q(i,j,k,m) = p[m]; }
                if (nq > NPRIM) {
                    const auto mix = eos.mix(p[QY]);
                    q(i,j,k,NPRIM) = eos.temperature(p[QRHO], p[QP], p[QY])
                        + Real(0.5) * (p[QU]*p[QU] + p[QV]*p[QV] + p[QW]*p[QW]) / (mix.cv + mix.R);
                }
            });
            if (cut && m_bullet.active) {
                // A cell the bullet has just uncovered has no history; it starts from the gas behind it.
                ParallelFor(b2, [=] AMREX_GPU_DEVICE (int i, int j, int k) {
                    if (v0(i,j,k) <= 0 && v1(i,j,k) > 0 && k > b2.smallEnd(2)) {
                        for (int m = 0; m < nq; ++m) { q(i,j,k,m) = q(i,j,k-1,m); }
                    }
                });
            }
            ParallelFor(b1, [=] AMREX_GPU_DEVICE (int i, int j, int k) {
                shock(i,j,k) = flux == FLUX_HLL ? 1 : 0;
                if (cut && v0(i,j,k) <= 0 && v1(i,j,k) <= 0) { return; }
                Real g[3][NPRIM], c[NPRIM];
                for (int m = 0; m < NPRIM; ++m) { c[m] = q(i,j,k,m); }
                for (int d = 0; d < 3; ++d) {
                    const IntVect o = IntVect::TheDimensionVector(d), iv(i, j, k);
                    const bool ok = !cut || (v0(iv) > 0 && v0(iv-o) > 0 && v0(iv+o) > 0 && ap[d](iv) > 0 && ap[d](iv+o) > 0);
                    for (int m = 0; m < NPRIM; ++m) { g[d][m] = ok ? limited_slope(c[m] - q(iv-o,m), q(iv+o,m) - c[m], lim) : 0; }
                    if (ok && flux == FLUX_HYBRID) { shock(iv) = amrex::max(shock(iv), shock_strength(q(iv-o,QP), q(iv+o,QP), q(iv+o,QU+d) - q(iv-o,QU+d))); }
                }
                // Steep slopes inside a strong shock along the grid ripple it even with HLL, so there they ease to the gentlest ones.
                if (flux == FLUX_HYBRID && shock(i,j,k) > 0) {
                    for (int d = 0; d < 3; ++d) {
                        const IntVect o = IntVect::TheDimensionVector(d), iv(i, j, k);
                        for (int m = 0; m < NPRIM; ++m) {
                            if (g[d][m] != 0) { g[d][m] += shock(iv) * (limited_slope(c[m] - q(iv-o,m), q(iv+o,m) - c[m], LIM_MINMOD) - g[d][m]); }
                        }
                    }
                }
                Real h[NPRIM];
                for (int m = 0; m < NPRIM; ++m) { h[m] = c[m]; }
                if (hancock) {
                    const Real rc2 = c[QRHO] * eos.sound2(c[QRHO], c[QP], c[QY]);
                    for (int d = 0; d < 3; ++d) {
                        const Real a = Real(0.5) * dtdx[d];
                        for (int m = 0; m < NPRIM; ++m) { h[m] -= a * c[QU+d] * g[d][m]; }
                        h[QRHO] -= a * c[QRHO] * g[d][QU+d];
                        h[QP] -= a * rc2 * g[d][QU+d];
                        h[QU+d] -= a * g[d][QP] / c[QRHO];
                    }
                }
                // Drop to first order wherever an edge state would approach vacuum.
                bool good = h[QRHO] > Real(0.1) * c[QRHO] && h[QP] > Real(0.1) * c[QP];
                for (int d = 0; d < 3; ++d) {
                    good = good && h[QRHO] - Real(0.5) * std::abs(g[d][QRHO]) > Real(0.1) * c[QRHO]
                                && h[QP] - Real(0.5) * std::abs(g[d][QP]) > Real(0.1) * c[QP];
                }
                h[QY] = amrex::min(amrex::max(h[QY], Real(0)), Real(1));
                h[QA] = amrex::min(amrex::max(h[QA], Real(0)), Real(1));
                for (int m = 0; m < NPRIM; ++m) {
                    w(i,j,k,m) = good ? h[m] : c[m];
                    for (int d = 0; d < 3; ++d) { s(i,j,k,m + d * NPRIM) = good ? Real(0.5) * g[d][m] : 0; }
                }
            });
            // Velocity gradients (0-8), eddy viscosity over density (9) and enthalpy (10).
            Array4<Real> t{};
            Elixir thold;
            if (mixed) {
                tfab.resize(b1, 11);
                thold = tfab.elixir();
                t = tfab.array();
                auto const& rate = L.rate[mfi].array();
                const GpuArray<Real, 3> dxi{1 / dx[0], 1 / dx[1], 1 / dx[2]};
                ParallelFor(b1, [=] AMREX_GPU_DEVICE (int i, int j, int k) {
                    const IntVect iv(i, j, k);
                    for (int m = 0; m < 11; ++m) { t(iv,m) = 0; }
                    if (wall.on && bx.contains(iv)) { rate(iv,3) = 0; rate(iv,4) = 0; }
                    if (cut && v0(iv) <= 0 && v1(iv) <= 0) { return; }
                    Real g[3][3], heat2 = 0;
                    for (int d = 0; d < 3; ++d) {
                        const IntVect o = IntVect::TheDimensionVector(d);
                        const bool lo = !cut || (v0(iv-o) > 0 && ap[d](iv) > 0), hi = !cut || (v0(iv+o) > 0 && ap[d](iv+o) > 0);
                        const Real f = dxi[d] / amrex::max(1, int(lo) + int(hi));
                        for (int m = 0; m < 3; ++m) {
                            g[m][d] = f * ((hi ? q(iv+o,QU+m) : q(iv,QU+m)) - (lo ? q(iv-o,QU+m) : q(iv,QU+m)));
                            t(iv, 3 * m + d) = g[m][d];
                        }
                        const Real dT = f * ((hi ? q(iv+o,NPRIM) : q(iv,NPRIM)) - (lo ? q(iv-o,NPRIM) : q(iv,NPRIM)));
                        heat2 += dT * dT;
                    }
                    Real s2 = 0, w2 = 0;
                    for (int m = 0; m < 3; ++m) {
                        for (int d = 0; d < 3; ++d) {
                            s2 += Real(0.5) * (g[m][d] + g[d][m]) * (g[m][d] + g[d][m]);
                            w2 += Real(0.5) * (g[m][d] - g[d][m]) * (g[m][d] - g[d][m]);
                        }
                    }
                    const Real strain = std::sqrt(s2);
                    const Real ct = turb.heat(q(iv,QK), q(iv,QEPS), std::sqrt(heat2) / q(iv,NPRIM), eos.sound2(q(iv,QRHO), q(iv,QP), q(iv,QY)));
                    t(iv,9) = turb.on ? turb.nut(q(iv,QK), q(iv,QEPS), strain, ct) : Real(0);
                    if (wall.on) { t(iv,9) += wall.viscosity(eos.temperature(q(iv,QRHO), q(iv,QP), q(iv,QY))) / q(iv,QRHO); }
                    t(iv,10) = (eos.rho_e(q(iv,QRHO), q(iv,QP), q(iv,QY)) + q(iv,QP)) / q(iv,QRHO);
                    if (bx.contains(iv)) {
                        // Using the rotation rate keeps shock waves from producing turbulence.
                        rate(iv,0) = amrex::min(s2, strain * std::sqrt(w2));
                        rate(iv,1) = strain;
                        rate(iv,2) = ct;
                    }
                });
            }
            for (int d = 0; d < 3; ++d) {
                auto const& F = L.flux[d][mfi].array();
                auto const& a = ap[d];
                const IntVect o = IntVect::TheDimensionVector(d);
                ParallelFor(L.flux[d][mfi].box(), [=] AMREX_GPU_DEVICE (int i, int j, int k) {
                    const IntVect iv(i, j, k), il = iv - o;
                    const Real area = a(iv);
                    Real f[NCONS] = {};
                    const bool lf = !cut || v0(il) > 0 || v1(il) > 0, rf = !cut || v0(iv) > 0 || v1(iv) > 0;
                    if (area > 0 && (lf || rf)) {
                        Real l[NPRIM], r[NPRIM];
                        for (int m = 0; m < NPRIM; ++m) {
                            l[m] = w(il,m) + s(il,m + d * NPRIM);
                            r[m] = w(iv,m) - s(iv,m + d * NPRIM);
                        }
                        l[QY] = amrex::min(amrex::max(l[QY], Real(0)), Real(1));
                        r[QY] = amrex::min(amrex::max(r[QY], Real(0)), Real(1));
                        l[QA] = amrex::min(amrex::max(l[QA], Real(0)), Real(1));
                        r[QA] = amrex::min(amrex::max(r[QA], Real(0)), Real(1));
                        // The rows just ahead of and behind a shock need it too, so this looks one cell to every side of the face.
                        Real part = amrex::max(shock(il), shock(iv));
                        for (int e = 0; e < 3; ++e) {
                            if (e == d) { continue; }
                            const IntVect side = IntVect::TheDimensionVector(e);
                            part = amrex::max(part, amrex::max(shock(il-side), shock(il+side)), amrex::max(shock(iv-side), shock(iv+side)));
                        }
                        if (part < 1) { hllc(lf ? l : r, rf ? r : l, d, f, eos); }
                        if (part > 0) {
                            Real smooth[NCONS];
                            hll(lf ? l : r, rf ? r : l, d, smooth, eos);
                            for (int m = 0; m < NCONS; ++m) { f[m] += part * (smooth[m] - f[m]); }
                        }
                        if (mixed && lf && rf) { add_mixing(q, t, il, iv, d, dx[d], dt, turb, f); }
                    }
                    for (int m = 0; m < NCONS; ++m) { F(i,j,k,m) = area * f[m]; }
                });
            }
        }
    }
}

WallCells Solver::wall_cells (int lev, MFIter const& mfi, Real dt) const
{
    auto const& L = m_lev[lev];
    WallCells w{m_wall, m_eos, m_rho_min, m_p_min, geom[lev].CellSize(0), dt / geom[lev].CellSize(0),
                geom[lev].ProbLo(0), geom[lev].ProbLo(1), geom[lev].ProbLo(2), L.U[mfi].const_array(), L.V0[mfi].const_array(),
                L.V1[mfi].const_array(), L.ap[0][mfi].const_array(), L.ap[1][mfi].const_array(), L.ap[2][mfi].const_array(), {}};
    w.rifling = m_rifling;
    if ((m_wall.on || m_bullet.free) && m_bullet.active && L.cut[mfi]) {
        const double base = m_bullet.base(m_time), time = m_time + 0.5 * dt;
        w.bits = (*L.bits)[mfi].const_array();
        w.reach = m_bullet.r_max + w.h;
        w.back = base - w.h;
        w.front = m_bullet.base(m_time + dt) + m_bullet.length + w.h;
        w.speed = m_bullet.speed(time);
        w.spin = m_bullet.spin(time);
    }
    return w;
}

void Solver::update (int lev, Real dt)
{
    auto& L = m_lev[lev];
    auto const dx = geom[lev].CellSizeArray();
    const GpuArray<Real, 3> dtdx{dt / dx[0], dt / dx[1], dt / dx[2]};
    const Eos eos = m_eos;
    const Real rmin = m_rho_min, pmin = m_p_min;
    // rk2 averages two whole steps.
    const Real share = m_rk2 ? 0.5 : 1.0;
#ifdef AMREX_USE_OMP
#pragma omp parallel if (Gpu::notInLaunchRegion())
#endif
    for (MFIter mfi(L.U, MFItInfo().SetDynamic(true)); mfi.isValid(); ++mfi) {
        auto const& U = L.U[mfi].const_array();
        auto const& Q = L.Q[mfi].array();
        auto const& v0 = L.V0[mfi].const_array();
        auto const& v1 = L.V1[mfi].const_array();
        auto const& fx = L.flux[0][mfi].const_array();
        auto const& fy = L.flux[1][mfi].const_array();
        auto const& fz = L.flux[2][mfi].const_array();
        auto const& ax = L.ap[0][mfi].const_array();
        auto const& ay = L.ap[1][mfi].const_array();
        auto const& az = L.ap[2][mfi].const_array();
        const bool cut = L.cut[mfi];
        if (!L.active[mfi]) { continue; }
        const WallCells rub = wall_cells(lev, mfi, dt);
        auto const rate = rub.wall.on ? L.rate[mfi].array() : Array4<Real>{};
        auto const taken = m_rec.on ? L.heat[mfi].array() : Array4<Real>{};
        const Real cell = dx[0] * dx[1] * dx[2];
        ParallelFor(mfi.validbox(), [=] AMREX_GPU_DEVICE (int i, int j, int k) {
            for (int m = 0; m < NCONS; ++m) {
                Q(i,j,k,m) = v0(i,j,k) * U(i,j,k,m) - dtdx[0] * (fx(i+1,j,k,m) - fx(i,j,k,m))
                           - dtdx[1] * (fy(i,j+1,k,m) - fy(i,j,k,m)) - dtdx[2] * (fz(i,j,k+1,m) - fz(i,j,k,m));
            }
            if (!cut) { return; }
            if (v0(i,j,k) <= 0 && v1(i,j,k) <= 0) {
                // Gas from another level that ran into this closed cell: the wall takes its momentum.
                for (int d = 0; d < 3; ++d) { Q(i,j,k,UMX+d) = 0; }
                return;
            }
            // Wall area from the openings: a closed cell surface sums to zero.
            const Real A[3] = {(ax(i,j,k) - ax(i+1,j,k)) * dtdx[0], (ay(i,j,k) - ay(i,j+1,k)) * dtdx[1], (az(i,j,k) - az(i,j,k+1)) * dtdx[2]};
            const Real dV = v1(i,j,k) - v0(i,j,k);
            const Real A2 = A[0]*A[0] + A[1]*A[1] + A[2]*A[2];
            if (A2 <= 0 && dV == 0) { return; }
            const int kq = (v0(i,j,k) <= 0) ? k - 1 : k;
            Real u[NCONS], q[NPRIM];
            for (int m = 0; m < NCONS; ++m) { u[m] = U(i,j,kq,m); }
            cons_to_prim(u, q, eos, rmin, pmin);
            Real un = 0;
            if (A2 > 0) { un = (q[QU] * A[0] + q[QV] * A[1] + q[QW] * A[2] - dV) / std::sqrt(A2); }
            const Real p = wall_pressure(q, un, eos);
            for (int d = 0; d < 3; ++d) { Q(i,j,k,UMX+d) -= p * A[d]; }
            Q(i,j,k,UE) -= p * dV;
            if (rub.wall.on) {
                const Friction f = rub(i, j, k, q);
                for (int d = 0; d < 3; ++d) { Q(i,j,k,UMX+d) += f.still[d] + f.bullet[d]; }
                Q(i,j,k,UE) += f.work - f.heat - f.bullet_heat;
                if (taken) { taken(i,j,k,0) += share * f.heat * cell; taken(i,j,k,1) += share * f.h * cell; }
                rate(i,j,k,3) = f.production;
                rate(i,j,k,4) = f.y;
            }
        });
    }
    L.Q.FillBoundary(geom[lev].periodicity());

    if (L.gave) { L.give.setVal(0); }
    ReduceOps<ReduceOpSum> give_ops;
    ReduceData<Long> gave(give_ops);
    ReduceOps<ReduceOpSum, ReduceOpSum> ops;
    ReduceData<Long, Long> counts(ops);
#ifdef AMREX_USE_OMP
#pragma omp parallel if (Gpu::notInLaunchRegion())
#endif
    {
        FArrayBox hat;
        for (MFIter mfi(L.U, MFItInfo().SetDynamic(true)); mfi.isValid(); ++mfi) {
            const Box bx = mfi.validbox();
            // Boxes a finer level covers completely get their state from average_down.
            if (!L.active[mfi]) { continue; }
            auto const& U = L.U[mfi].array();
            auto const& Q = L.Q[mfi].array();
            const bool cut = L.cut[mfi];
            Elixir hold;
            if (cut) {
                auto const& v1 = L.V1[mfi].const_array();
                auto const& nb = L.nb[mfi].const_array();
                auto const& cnt = L.N[mfi].const_array();
                auto const& msk = L.mask[mfi].const_array();
                const GpuArray<Array4<Real const>, 3> ap{L.ap[0][mfi].const_array(), L.ap[1][mfi].const_array(), L.ap[2][mfi].const_array()};
                auto const& give = L.give[mfi].array();
                auto const& far = L.far[mfi].const_array();
                const Box inside = geom[lev].Domain();
                // A closed cell can hold gas when the bullet has just covered it, or when it came in from another level.
                ParallelFor(amrex::grow(bx, 2), [=] AMREX_GPU_DEVICE (int i, int j, int k) {
                    if (!msk(i,j,k) || v1(i,j,k) <= 0) { return; }
                    for (int q = 0; q < 6; ++q) {
                        IntVect o(i, j, k);
                        o[q/2] += q % 2 ? -1 : 1;
                        if (!msk(o) || v1(o) > 0 || Q(o,URHO) == 0 || heir(msk, v1, far, o) != q) { continue; }
                        for (int m = 0; m < NCONS; ++m) { Q(i,j,k,m) += Q(o,m); }
                    }
                });
                give_ops.eval(bx, gave, [=] AMREX_GPU_DEVICE (int i, int j, int k) -> GpuTuple<Long> {
                    if (!msk(i,j,k) || v1(i,j,k) > 0 || Q(i,j,k,URHO) == 0) { return {0}; }
                    const int q = heir(msk, v1, far, IntVect(i, j, k));
                    if (q < 0) { return {0}; }
                    IntVect o(i, j, k);
                    o[q/2] += q % 2 ? 1 : -1;
                    if (msk(o)) { return {0}; }
                    for (int m = 0; m < NCONS; ++m) { HostDevice::Atomic::Add(&give(o,m), Q(i,j,k,m)); }
                    return {1};
                });
                const Box b1 = amrex::grow(bx, 1);
                hat.resize(b1, NCONS);
                hold = hat.elixir();
                auto const& h = hat.array();
                give_ops.eval(b1, gave, [=] AMREX_GPU_DEVICE (int i, int j, int k) -> GpuTuple<Long> {
                    const int set = nb(i,j,k);
                    if (!set) { return {0}; }
                    Real vol = 0, sum[NCONS] = {};
                    for (int c = 0; c < 27; ++c) {
                        if (!((set >> c) & 1)) { continue; }
                        const IntVect o(i + c % 3 - 1, j + (c / 3) % 3 - 1, k + c / 9 - 1);
                        const Real n = 1 / cnt(o);
                        vol += v1(o) * n;
                        for (int m = 0; m < NCONS; ++m) { sum[m] += Q(o,m) * n; }
                    }
                    // A sliver whose way out is on another level averages with the gas there, and hands it the difference.
                    // Six slivers can share one partner, so each may use a sixth of it.
                    Real there = 0, got[NCONS] = {};
                    const IntVect iv(i, j, k);
                    auto partner = [&] (int q, IntVect& o) {
                        const int d = q / 2, up = q % 2;
                        o = iv;
                        o[d] += up ? 1 : -1;
                        return !msk(o) && inside.contains(o) && far(o) > 0 && ap[d](up ? o : iv) > 0;
                    };
                    IntVect o;
                    if (vol < Real(0.5)) {
                        for (int q = 0; q < 6; ++q) {
                            if (!partner(q, o)) { continue; }
                            there += far(o) / 6;
                            for (int m = 0; m < NCONS; ++m) { got[m] += far(o) / 6 * U(o,m); }
                        }
                    }
                    for (int m = 0; m < NCONS; ++m) { h(i,j,k,m) = (sum[m] + got[m]) / (vol + there); }
                    if (there <= 0 || !bx.contains(iv)) { return {0}; }
                    for (int q = 0; q < 6; ++q) {
                        if (!partner(q, o)) { continue; }
                        HostDevice::Atomic::Add(&give(o,NCONS), Real(1) / 6);
                        for (int m = 0; m < NCONS; ++m) {
                            HostDevice::Atomic::Add(&give(o,m), far(o) / 6 / there * (sum[m] - vol * h(i,j,k,m)));
                        }
                    }
                    return {1};
                });
                auto const amb = m_amb;
                ParallelFor(bx, [=] AMREX_GPU_DEVICE (int i, int j, int k) {
                    if (v1(i,j,k) <= 0) {
                        for (int m = 0; m < NCONS; ++m) { U(i,j,k,m) = amb[m]; }
                        return;
                    }
                    if (!msk(i,j,k)) {
                        for (int m = 0; m < NCONS; ++m) { U(i,j,k,m) = Q(i,j,k,m) / v1(i,j,k); }
                        return;
                    }
                    Real sum[NCONS] = {};
                    for (int c = 0; c < 27; ++c) {
                        const IntVect o(i - (c % 3 - 1), j - ((c / 3) % 3 - 1), k - (c / 9 - 1));
                        if ((nb(o) >> c) & 1) {
                            for (int m = 0; m < NCONS; ++m) { sum[m] += h(o,m); }
                        }
                    }
                    for (int m = 0; m < NCONS; ++m) { U(i,j,k,m) = sum[m] / cnt(i,j,k); }
                });
            } else {
                ParallelFor(bx, NCONS, [=] AMREX_GPU_DEVICE (int i, int j, int k, int m) { U(i,j,k,m) = Q(i,j,k,m); });
            }
            auto const& msk = L.mask[mfi].const_array();
            ops.eval(bx, counts, [=] AMREX_GPU_DEVICE (int i, int j, int k) -> GpuTuple<Long, Long> {
                if (!msk(i,j,k)) { return {0, 0}; }
                const Real rho = U(i,j,k,URHO);
                const Real ke = Real(0.5) * (U(i,j,k,UMX)*U(i,j,k,UMX) + U(i,j,k,UMY)*U(i,j,k,UMY) + U(i,j,k,UMZ)*U(i,j,k,UMZ)) / rho;
                const Real Y = U(i,j,k,UY) / rho;
                if (rho > rmin && eos.pressure(rho, U(i,j,k,UE) - ke - U(i,j,k,UK), Y) > pmin) { return {0, 0}; }
                Real u[NCONS], q[NPRIM];
                for (int m = 0; m < NCONS; ++m) { u[m] = U(i,j,k,m); }
                if (is_lost(u)) { return {0, 1}; }
                cons_to_prim(u, q, eos, rmin, pmin);
                prim_to_cons(q, u, eos);
                for (int m = 0; m < NCONS; ++m) { U(i,j,k,m) = u[m]; }
                return {1, 0};
            });
        }
    }
    L.gave = amrex::get<0>(gave.value(give_ops)) > 0;
    const auto total = counts.value(ops);
    if (m_debug && amrex::get<0>(total) && m_dumps < 40) { list_floored(lev, false); }
    if (amrex::get<1>(total)) { throw std::runtime_error("NaN in the solution" + list_floored(lev, true)); }
    m_fixes += amrex::get<0>(total);
}

// Adds what slivers on this level handed to cells covered by the next finer level, or lying on the next coarser one.
void Solver::hand_over (int lev)
{
    auto& L = m_lev[lev];
    if (m_debug && m_step < 4) {
        amrex::Print() << "give " << lev << " gave " << L.gave << " shares " << L.give.sum(NCONS) << " most " << L.give.max(NCONS) << " mass " << L.give.min(0) << ' ' << L.give.max(0)
                       << " lowest here " << L.U.min(0) << (lev < finest_level ? " finer " + std::to_string(m_lev[lev+1].U.min(0)) : "") << "\n";
    }
    if (!L.gave) { return; }
    auto const& period = geom[lev].periodicity();
    if (lev < finest_level) {
        auto& F = m_lev[lev+1];
        MultiFab sum(boxArray(lev), DistributionMap(lev), NCONS + 1, 0);
        sum.setVal(0);
        sum.ParallelAdd(L.give, 0, 0, NCONS + 1, IntVect(1), IntVect(0), period);
        MultiFab part(amrex::coarsen(F.U.boxArray(), refRatio(lev)), F.U.DistributionMap(), NCONS + 1, 0);
        part.ParallelCopy(sum, 0, 0, NCONS + 1);
        MultiFab amount(F.U.boxArray(), F.U.DistributionMap(), NCONS, 1);
        amount.setVal(0);
#ifdef AMREX_USE_OMP
#pragma omp parallel if (Gpu::notInLaunchRegion())
#endif
        for (MFIter mfi(part); mfi.isValid(); ++mfi) {
            auto const& p = part[mfi].const_array();
            auto const& v = F.V1[mfi].const_array();
            auto const& u = F.U[mfi].const_array();
            auto const& a = amount[mfi].array();
            const bool flat = m_trial == 0;
            ParallelFor(mfi.validbox(), [=] AMREX_GPU_DEVICE (int i, int j, int k) {
                Real vol = 0, mean[NCONS] = {};
                for (int n = 0; n < 8; ++n) {
                    const IntVect f(2*i + (n & 1), 2*j + ((n >> 1) & 1), 2*k + (n >> 2));
                    vol += v(f) / 8;
                    for (int m = 0; m < NCONS; ++m) { mean[m] += v(f) / 8 * u(f,m); }
                }
                // Slivers took a share of this gas. Each small cell gives that share of its own, or a thin one beside dense ones would run empty.
                const Real taken = flat ? Real(0) : p(i,j,k,NCONS);
                for (int n = 0; n < 8; ++n) {
                    const IntVect f(2*i + (n & 1), 2*j + ((n >> 1) & 1), 2*k + (n >> 2));
                    for (int m = 0; m < NCONS; ++m) {
                        a(f,m) = vol > 0 ? v(f) * ((p(i,j,k,m) + taken * mean[m]) / vol - taken * u(f,m)) : Real(0);
                    }
                }
            });
        }
        deposit(lev + 1, amount);
    }
    if (lev > 0) {
        auto& C = m_lev[lev-1];
        MultiFab part(amrex::coarsen(L.U.boxArray(), refRatio(lev-1)), L.U.DistributionMap(), NCONS, 1);
        part.setVal(0);
#ifdef AMREX_USE_OMP
#pragma omp parallel if (Gpu::notInLaunchRegion())
#endif
        for (MFIter mfi(part); mfi.isValid(); ++mfi) {
            auto const& p = part[mfi].array();
            auto const& g = L.give[mfi].const_array();
            const Box have = L.give[mfi].box(), inside = mfi.validbox();
            ParallelFor(mfi.fabbox(), [=] AMREX_GPU_DEVICE (int i, int j, int k) {
                if (inside.contains(IntVect(i, j, k))) { return; }
                for (int n = 0; n < 8; ++n) {
                    const IntVect f(2*i + (n & 1), 2*j + ((n >> 1) & 1), 2*k + (n >> 2));
                    if (have.contains(f)) { for (int m = 0; m < NCONS; ++m) { p(i,j,k,m) += g(f,m) / 8; } }
                }
            });
        }
        MultiFab amount(boxArray(lev-1), DistributionMap(lev-1), NCONS, 1);
        amount.setVal(0);
        amount.ParallelAdd(part, 0, 0, NCONS, IntVect(1), IntVect(0), geom[lev-1].periodicity());
        deposit(lev - 1, amount);
    }
}

// Spreads what each cell receives over the cells it merges with, so a sliver never has to hold it alone.
void Solver::deposit (int lev, MultiFab& amount)
{
    auto& L = m_lev[lev];
    amount.FillBoundary(geom[lev].periodicity());
#ifdef AMREX_USE_OMP
#pragma omp parallel if (Gpu::notInLaunchRegion())
#endif
    for (MFIter mfi(L.U); mfi.isValid(); ++mfi) {
        if (!L.active[mfi]) { continue; }
        auto const& a = amount[mfi].const_array();
        auto const& v = L.V1[mfi].const_array();
        auto const& nb = L.nb[mfi].const_array();
        auto const& U = L.U[mfi].array();
        ParallelFor(mfi.validbox(), [=] AMREX_GPU_DEVICE (int i, int j, int k) {
            if (v(i,j,k) <= 0) { return; }
            for (int c = 0; c < 27; ++c) {
                const IntVect o(i - (c % 3 - 1), j - ((c / 3) % 3 - 1), k - (c / 9 - 1));
                const int set = nb(o);
                if (!((set >> c) & 1) || a(o,URHO) == 0) { continue; }
                Real vol = 0;
                for (int q = 0; q < 27; ++q) {
                    if ((set >> q) & 1) { vol += v(o[0] + q % 3 - 1, o[1] + (q / 3) % 3 - 1, o[2] + q / 9 - 1); }
                }
                for (int m = 0; m < NCONS; ++m) { U(i,j,k,m) += a(o,m) / vol; }
            }
        });
    }
}

// Fills far: covered cells from the finer level, cells outside this level from the coarser one.
void Solver::share_volumes ()
{
    for (int lev = 0; lev <= finest_level; ++lev) {
        auto& L = m_lev[lev];
        MultiFab::Copy(L.far, L.V1, 0, 0, 1, 0);
        if (lev < finest_level) {
            auto const& F = m_lev[lev+1];
            MultiFab part(amrex::coarsen(F.U.boxArray(), refRatio(lev)), F.U.DistributionMap(), 1, 0);
#ifdef AMREX_USE_OMP
#pragma omp parallel if (Gpu::notInLaunchRegion())
#endif
            for (MFIter mfi(part); mfi.isValid(); ++mfi) {
                auto const& p = part[mfi].array();
                auto const& v = F.V1[mfi].const_array();
                ParallelFor(mfi.validbox(), [=] AMREX_GPU_DEVICE (int i, int j, int k) {
                    p(i,j,k) = 0;
                    for (int n = 0; n < 8; ++n) { p(i,j,k) += v(2*i + (n & 1), 2*j + ((n >> 1) & 1), 2*k + (n >> 2)) / 8; }
                });
            }
            L.far.ParallelCopy(part, 0, 0, 1);
        }
        if (lev > 0) {
            auto const& C = m_lev[lev-1];
            MultiFab around(amrex::coarsen(L.U.boxArray(), refRatio(lev-1)), L.U.DistributionMap(), 1, 2);
            around.setVal(0);
            around.ParallelCopy(C.V1, 0, 0, 1, IntVect(0), IntVect(2), geom[lev-1].periodicity());
#ifdef AMREX_USE_OMP
#pragma omp parallel if (Gpu::notInLaunchRegion())
#endif
            for (MFIter mfi(L.far); mfi.isValid(); ++mfi) {
                auto const& f = L.far[mfi].array();
                auto const& a = around[mfi].const_array();
                const Box own = mfi.validbox();
                ParallelFor(mfi.fabbox(), [=] AMREX_GPU_DEVICE (int i, int j, int k) {
                    if (!own.contains(IntVect(i, j, k))) { f(i,j,k) = a(amrex::coarsen(IntVect(i, j, k), 2)); }
                });
            }
        }
        L.far.FillBoundary(geom[lev].periodicity());
    }
}

void Solver::react (int lev, Real dt)
{
    auto& L = m_lev[lev];
    const Eos eos = m_eos;
    const Turb turb = m_turb;
    const bool walls = m_wall.on;
    const Real rmin = m_rho_min, pmin = m_p_min;
#ifdef AMREX_USE_OMP
#pragma omp parallel if (Gpu::notInLaunchRegion())
#endif
    for (MFIter mfi(L.U, MFItInfo().SetDynamic(true)); mfi.isValid(); ++mfi) {
        if (!L.active[mfi]) { continue; }
        auto const& U = L.U[mfi].array();
        auto const& v = L.V1[mfi].const_array();
        auto const& rate = L.rate[mfi].const_array();
        ParallelFor(mfi.validbox(), [=] AMREX_GPU_DEVICE (int i, int j, int k) {
            if (v(i,j,k) <= 0) { return; }
            Real u[NCONS], q[NPRIM];
            for (int m = 0; m < NCONS; ++m) { u[m] = U(i,j,k,m); }
            cons_to_prim(u, q, eos, rmin, pmin);
            Real tk = q[QK], te = q[QEPS];
            if (walls && rate(i,j,k,4) > 0) { turb.react_wall(tk, te, rate(i,j,k,3), rate(i,j,k,4), dt); }
            else { turb.react(tk, te, rate(i,j,k,0), rate(i,j,k,1), rate(i,j,k,2), eos.sound2(q[QRHO], q[QP], q[QY]), dt); }
            U(i,j,k,UK) = q[QRHO] * tk;
            U(i,j,k,UEPS) = q[QRHO] * te;
        });
    }
}

void Solver::average_down ()
{
    for (int lev = finest_level; lev > 0; --lev) {
        auto const& F = m_lev[lev];
        auto& C = m_lev[lev-1];
        const BoxArray cba = amrex::coarsen(F.U.boxArray(), refRatio(lev-1));
        MultiFab tmp(cba, F.U.DistributionMap(), NCONS, 0);
#ifdef AMREX_USE_OMP
#pragma omp parallel if (Gpu::notInLaunchRegion())
#endif
        for (MFIter mfi(tmp); mfi.isValid(); ++mfi) {
            auto const& c = tmp[mfi].array();
            auto const& u = F.U[mfi].const_array();
            auto const& v = F.V1[mfi].const_array();
            auto const amb = m_amb;
            ParallelFor(mfi.validbox(), [=] AMREX_GPU_DEVICE (int i, int j, int k) {
                Real vol = 0, sum[NCONS] = {};
                for (int n = 0; n < 8; ++n) {
                    const IntVect f(2*i + (n & 1), 2*j + ((n >> 1) & 1), 2*k + (n >> 2));
                    vol += v(f);
                    for (int m = 0; m < NCONS; ++m) { sum[m] += v(f) * u(f,m); }
                }
                for (int m = 0; m < NCONS; ++m) { c(i,j,k,m) = vol > 0 ? sum[m] / vol : amb[m]; }
            });
        }
        C.U.ParallelCopy(tmp, 0, 0, NCONS);
    }
}

void Solver::euler_step (Real dt, bool hancock)
{
    for (int lev = 0; lev <= finest_level; ++lev) {
        fill_ghosts(lev, m_lev[lev].U);
        compute_flux(lev, dt, hancock);
    }
    for (int lev = finest_level; lev > 0; --lev) {
        for (int d = 0; d < 3; ++d) {
            amrex::average_down_faces(m_lev[lev].flux[d], m_lev[lev-1].flux[d], refRatio(lev-1), geom[lev-1]);
        }
    }
    m_impulse = m_bullet.released ? bullet_impulse(dt) : 0;
    for (int lev = 0; lev <= finest_level; ++lev) {
        update(lev, dt);
        if (m_turb.on) { react(lev, dt); }
    }
    auto trace = [&] (char const* when) {
        if (!m_debug || finest_level < 6) { return; }
        for (double z : {48.43e-3, 48.93e-3, 49.43e-3}) {
            IntVect iv;
            const double x[3] = {7.75e-3, 0.25e-3, z};
            for (int d = 0; d < 3; ++d) { iv[d] = int(std::floor((x[d] - geom[6].ProbLo(d)) / geom[6].CellSize(d))); }
            for (MFIter mfi(m_lev[6].U); mfi.isValid(); ++mfi) {
                if (!mfi.validbox().contains(iv)) { continue; }
                amrex::Print() << "trace " << when << " step " << m_step << " t " << m_time << " dt " << dt << " z " << z << " V " << m_lev[6].V1[mfi].sum<RunOn::Device>(Box(iv, iv), 0);
                for (int m = 0; m < 5; ++m) { amrex::Print() << ' ' << m_lev[6].U[mfi].sum<RunOn::Device>(Box(iv, iv), m); }
                amrex::Print() << "\n";
            }
        }
    };
    trace("before");
    for (int lev = 0; lev <= finest_level; ++lev) { hand_over(lev); }
    trace("after");
    if (m_debug && m_step % 20 == 0) {
        for (int lev = 4; lev <= finest_level; ++lev) {
            const IntVect at = m_lev[lev].U.minIndex(0);
            amrex::Print() << "lowest step " << m_step << " level " << lev << " rho " << m_lev[lev].U.min(0);
            for (int d = 0; d < 3; ++d) { amrex::Print() << ' ' << (geom[lev].ProbLo(d) + (at[d] + 0.5) * geom[lev].CellSize(d)) * 1e3; }
            for (MFIter mfi(m_lev[lev].U); mfi.isValid(); ++mfi) {
                if (mfi.validbox().contains(at)) {
                    amrex::Print() << " V " << m_lev[lev].V1[mfi].sum<RunOn::Device>(Box(at, at), 0) << " box " << mfi.validbox() << at << " before "
                                   << m_lev[lev].Q[mfi].sum<RunOn::Device>(Box(at, at), 0);
                }
            }
            amrex::Print() << "\n";
        }
    }
    average_down();
}

void Solver::advance (Real dt)
{
    const bool still = m_bullet.active && m_bullet.base(m_time) == m_bullet.base(m_time + dt);
    if (m_bullet.active && !(still && m_still)) {
        for (int lev = 0; lev <= finest_level; ++lev) { move_geometry(lev, m_time, m_time + dt); }
        sync_apertures();
        share_volumes();
        for (int lev = 0; lev <= finest_level; ++lev) {
            const Box tube = tube_box(lev, m_time, m_time + dt);
#ifdef AMREX_USE_OMP
#pragma omp parallel if (Gpu::notInLaunchRegion())
#endif
            for (MFIter mfi(m_lev[lev].U, MFItInfo().SetDynamic(true)); mfi.isValid(); ++mfi) {
                const Box b = tube & amrex::grow(mfi.validbox(), 3);
                if (b.ok()) { build_neighborhoods(lev, mfi.index(), b); }
            }
        }
    }
    m_still = still;
    if (!m_rk2) { euler_step(dt, true); return; }

    AMREX_ALWAYS_ASSERT_WITH_MESSAGE(!m_bullet.active, "rk2 supports static geometry only");
    Vector<MultiFab> old(finest_level + 1);
    for (int lev = 0; lev <= finest_level; ++lev) {
        old[lev].define(boxArray(lev), DistributionMap(lev), NCONS, 0);
        MultiFab::Copy(old[lev], m_lev[lev].U, 0, 0, NCONS, 0);
    }
    euler_step(dt, false);
    euler_step(dt, false);
    for (int lev = 0; lev <= finest_level; ++lev) {
        MultiFab::LinComb(m_lev[lev].U, 0.5, old[lev], 0, 0.5, m_lev[lev].U, 0, 0, NCONS, 0);
    }
}

Real Solver::compute_dt ()
{
    Real fastest = 0, gas = 0;
    using Place = ValLocPair<Real, Dim3>;
    const Eos eos = m_eos;
    const Turb turb = m_turb;
    const Wall wall = m_wall;
    const Real rmin = m_rho_min, pmin = m_p_min;
    for (int lev = 0; lev <= finest_level; ++lev) {
        auto& L = m_lev[lev];
        auto const dxi = geom[lev].InvCellSizeArray();
        const Real diff = 12 * m_cfl * dxi[0] * dxi[0];
        ReduceOps<ReduceOpMax, ReduceOpMax> ops;
        ReduceData<Place, Real> top(ops);
#ifdef AMREX_USE_OMP
#pragma omp parallel if (Gpu::notInLaunchRegion())
#endif
        for (MFIter mfi(L.U, MFItInfo().SetDynamic(true)); mfi.isValid(); ++mfi) {
            if (!L.active[mfi]) { continue; }
            auto const& U = L.U[mfi].const_array();
            auto const& v = L.V1[mfi].const_array();
            auto const& msk = L.mask[mfi].const_array();
            auto const rate = turb.on ? L.rate[mfi].const_array() : Array4<Real const>{};
            ops.eval(mfi.validbox(), top, [=] AMREX_GPU_DEVICE (int i, int j, int k) -> GpuTuple<Place, Real> {
                if (v(i,j,k) <= 0 || !msk(i,j,k)) { return {Place{Real(0), Dim3{i, j, k}}, Real(0)}; }
                Real u[NCONS], q[NPRIM];
                for (int m = 0; m < NCONS; ++m) { u[m] = U(i,j,k,m); }
                cons_to_prim(u, q, eos, rmin, pmin);
                const Real c = std::sqrt(eos.sound2(q[QRHO], q[QP], q[QY]));
                const Real alone = (std::abs(q[QU]) + c) * dxi[0] + (std::abs(q[QV]) + c) * dxi[1] + (std::abs(q[QW]) + c) * dxi[2];
                Real s = alone;
                if (turb.on) { s += diff * turb.nut(q[QK], q[QEPS], rate(i,j,k,1), rate(i,j,k,2)); }
                if (wall.on) { s += diff * wall.viscosity(eos.temperature(q[QRHO], q[QP], q[QY])) / q[QRHO]; }
                return {Place{s, Dim3{i, j, k}}, alone};
            });
        }
        const auto most = top.value(ops);
        gas = std::max(gas, amrex::get<1>(most));
        if (amrex::get<0>(most).value > fastest) {
            fastest = amrex::get<0>(most).value;
            const Dim3 at = amrex::get<0>(most).index;
            const int n[3] = {at.x, at.y, at.z};
            m_limit.h = geom[lev].CellSize(0);
            for (int d = 0; d < 3; ++d) { m_limit.x[d] = geom[lev].ProbLo(d) + (n[d] + 0.5) * geom[lev].CellSize(d); }
        }
    }
    Real dt = m_cfl / fastest;
    m_limit.gas_dt = m_cfl / gas;
    if (m_bullet.active) {
        const Real w = std::abs(m_bullet.speed(m_time));
        if (w > 0) { dt = std::min(dt, Real(0.4) * geom[finest_level].CellSize(2) / w); }
    }
    return dt;
}

void Solver::run ()
{
    auto field_due = [&] (Real dt) {
        if (m_time < m_next_field * (1 - 1e-9)) { return; }
        write_field("field", m_field_box, m_field_level);
        if (!m_wide_box.empty()) { write_field("wide", m_wide_box, m_wide_level); }
        if (m_field_gas) {
            write_field("gas", m_field_box, m_field_level, true);
            if (m_rec.on && m_rec.can) {
                if (dt > 0) { for (int lev = 0; lev <= finest_level; ++lev) { fill_ghosts(lev, m_lev[lev].U); } }
                write_wall_flux(dt);
            }
        }
        ++m_nfield;
        while (m_next_field <= m_time) { m_next_field += m_next_field < m_field_switch * (1 - 1e-9) ? m_field_dt : m_field_dt_late; }
    };
    if (!m_restart) {
        m_next_slice = m_slice_dt;
        m_next_field = m_field_box.empty() ? 1e30 : 0;
        write_diag(0);
        write_probes();
        if (m_slice_dt > 0) { write_slice(); }
        field_due(0);
    }
    auto count_cells = [&] {
        long n = 0;
        for (int lev = 0; lev <= finest_level; ++lev) { n += boxArray(lev).numPts(); }
        return n;
    };
    long cells = count_cells();
    double updates = 0;
    const double w0 = amrex::second();
    double next_chk = m_chk_wall;
    while (m_time < m_stop * (1 - 1e-12) && m_step < m_max_step) {
        if (!m_dropped && m_bullet.active && m_bullet.base(m_time) > m_drop_z) { drop_zones(); cells = count_cells(); }
        Real next = compute_dt();
        if (m_step < 10) { next *= 0.2; } else if (m_last_dt > 0) { next = std::min(next, Real(1.2) * m_last_dt); }
        const double left = m_stop - m_time;
        Real dt = std::min(next, Real(left));
        // A float that rounded down would leave a sliver of time for one more step.
        if (dt < left && dt < next) { dt = std::nextafter(dt, next); }
        advance(dt);
        m_time += dt;
        m_bullet.push(m_time, m_impulse);
        m_last_dt = dt;
        ++m_step;
        updates += double(cells);
        write_probes();
        const double wall = amrex::second() - w0;
        const bool done = m_time >= m_stop * (1 - 1e-12);
        const bool last = done || m_step == m_max_step || (m_wall_limit > 0 && wall > m_wall_limit);
        if (m_step % m_diag_int == 0 || last) {
            write_diag(dt);
            amrex::Print() << "step " << m_step << " t " << m_time * 1e3 << " ms dt " << dt << " wall " << wall
                           << " s, " << updates / wall << " cell-steps/s, fixes " << m_fixes << ", dt set at "
                           << m_limit.x[0] * 1e3 << " " << m_limit.x[1] * 1e3 << " " << m_limit.x[2] * 1e3 << " mm by a " << m_limit.h * 1e3
                           << " mm cell, " << m_limit.gas_dt << " without mixing" << std::endl;
        }
        const bool sound = !m_surf.empty() && m_time >= m_next_surf * (1 - 1e-12), record = m_rec.on && m_time >= m_next_rec * (1 - 1e-12);
        if (sound || record) { for (int lev = 0; lev <= finest_level; ++lev) { fill_ghosts(lev, m_lev[lev].U); } }
        if (sound) { write_surface(); }
        if (record) { write_records(dt); }
        if (m_slice_dt > 0 && (m_time >= m_next_slice || done)) {
            write_slice();
            m_next_slice += m_next_slice < m_slice_switch * (1 - 1e-9) ? m_slice_dt : m_slice_late;
        }
        field_due(dt);
        if (m_chk_wall > 0 && !done && (last || wall > next_chk)) { write_checkpoint(); next_chk = wall + m_chk_wall; }
        if (last) { break; }
    }
    write_heat();
    flush_records();
    if (m_time < m_stop * (1 - 1e-12)) { amrex::Print() << "STOPPED EARLY at " << m_time << " s\n"; }
    else { clear_checkpoints(); }
    amrex::Print() << "done: " << m_step << " steps, " << amrex::second() - w0 << " s\n";
}
