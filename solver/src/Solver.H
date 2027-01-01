#pragma once
#include "Bullet.H"
#include "Eos.H"
#include "Json.H"
#include "Solid.H"
#include "Turbulence.H"
#include "Wall.H"
#include <AMReX_AmrMesh.H>
#include <AMReX_MultiFab.H>
#include <AMReX_iMultiFab.H>
#include <array>
#include <cstdint>
#include <fstream>
#include <memory>

// Stops the run if anything written to a file so far didn't reach it.
void check_written (std::ofstream& f, std::string const& path);
// Renames a file or folder, in place of a file that is there already.
void move_path (std::string const& from, std::string const& to);

// Axis-aligned box, z cylinder (radius, z0, z1 and an optional inner radius) or sphere, used for refinement zones and initial regions.
struct Shape {
    enum Kind { Box, Cyl, Sphere } kind = Box;
    amrex::GpuArray<amrex::Real, 6> v{};
    int n = 0;
    AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
    bool contains (amrex::Real x, amrex::Real y, amrex::Real z, amrex::Real pad = 0) const noexcept {
        if (kind == Box) {
            return x > v[0]-pad && y > v[1]-pad && z > v[2]-pad && x < v[3]+pad && y < v[4]+pad && z < v[5]+pad;
        }
        if (kind == Cyl) {
            const amrex::Real r = std::hypot(x, y);
            return r < v[0]+pad && z > v[1]-pad && z < v[2]+pad && (n < 4 || r > v[3]-pad);
        }
        return std::sqrt((x-v[0])*(x-v[0]) + (y-v[1])*(y-v[1]) + (z-v[2])*(z-v[2])) < v[3]+pad;
    }
    static Shape parse (std::string const& prefix);
};

// The cells of one level that count as inside the can: whole ones between its rear and a plane ahead, within the recorder's radius.
// Only whole ones, so air sliding along the outside of a face isn't counted.
struct CanCells {
    int k0 = 0, k1 = 0;
    amrex::Real r = 0, x0 = 0, y0 = 0, h = 0;
    AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
    bool within (int i, int j) const noexcept { return std::hypot(x0 + (i + amrex::Real(0.5)) * h, y0 + (j + amrex::Real(0.5)) * h) < r; }
    AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
    bool operator() (int i, int j, int k) const noexcept { return k >= k0 && k < k1 && within(i, j); }
};

// How much of a cell the bullet covers, and sums whose order a GPU varies, need double precision. Metal has none, so there the host runs f.
template <class F>
void in_double (amrex::Box const& cells, F const& f)
{
#ifdef AMREX_USE_SYCL
    amrex::Gpu::streamSynchronize();
    amrex::LoopOnCpu(cells, f);
#else
    amrex::ParallelFor(cells, f);
#endif
}

class Solver : public amrex::AmrMesh {
public:
    Solver ();
    void init ();
    void run ();

    // Everything below is internal. It's public because CUDA doesn't allow kernels in private members.
    // Sub-cells per cell edge used to measure volumes and face openings.
    static constexpr int NS = 8;
    using BitFab = amrex::BaseFab<std::uint64_t>;

    struct Level {
        amrex::MultiFab U, Q, V0, V1, N, rate;
        // What slivers beside another level hand to the cells there, last the share of each cell they took, and whether any did in this step.
        amrex::MultiFab give;
        // V1 as the level that owns each cell measures it; the levels' own figures differ in tight corners.
        // Not `far`, which Windows' headers define as a macro.
        amrex::MultiFab beyond;
        bool gave = false;
        amrex::Array<amrex::MultiFab, 3> ap, flux;
        amrex::iMultiFab mask, nb;
        std::unique_ptr<amrex::FabArray<BitFab>> bits;
        // For the recorder: heat the walls took so far and the coefficient behind it, and solid sub-cells of the barrel minus the can's.
        amrex::MultiFab heat;
        amrex::iMultiFab who;
        // cut: some cells aren't plain open cells; active: some cells aren't covered by a finer level.
        amrex::LayoutData<int> cut, active;
        amrex::Gpu::DeviceVector<amrex::GpuArray<double, 2>> span;
        int span_half = 0;
    };
    struct Probe { std::string name; amrex::RealVect x; int lev = -1, box = -1; amrex::IntVect iv; };
    struct ProbeCell { amrex::Array4<amrex::Real const> U, V; amrex::IntVect iv; };
    struct Zone { Shape shape; int level; bool until_exit; };
    // A point of the recording surface, with its place inside the block of eight cells it reads from.
    struct SurfacePoint { amrex::Array4<amrex::Real const> U, V; amrex::IntVect iv; amrex::GpuArray<amrex::Real, 3> w; };
    struct Region { Shape shape; amrex::Real p, rho, u, v, w0, w1, Y, A; };

    void ErrorEst (int lev, amrex::TagBoxArray& tags, amrex::Real time, int ngrow) override;
    void MakeNewLevelFromScratch (int lev, amrex::Real time, amrex::BoxArray const& ba,
                                  amrex::DistributionMapping const& dm) override;

    amrex::Gpu::DeviceVector<Zone> active_zones () const;
    // Stops the run if any cell that a zone asks to refine was left coarse.
    void check_zones ();
    void read_handoff (std::string const& path);
    void build_masks ();
    void build_static_geometry (int lev);
    void move_geometry (int lev, double t0, double t1);
    void measure_static (int lev, int box, amrex::Box const& cells);
    void build_neighborhoods (int lev, int box, amrex::Box const& cells);
    void sync_apertures ();
    amrex::Box tube_box (int lev, double t0, double t1) const;

    void build_geometry ();
    // Rebuilds the grids without the zones that are only needed while the bullet is in the can.
    void drop_zones ();
    bool checkpoint_dropped () const;
    void init_state ();
    void fill_ghosts (int lev, amrex::MultiFab& U);
    void apply_bc (amrex::MultiFab& mf, amrex::Geometry const& g) const;
    void euler_step (amrex::Real dt, bool hancock);
    void compute_flux (int lev, amrex::Real dt, bool hancock);
    void update (int lev, amrex::Real dt);
    void react (int lev, amrex::Real dt);
    void average_down ();
    void hand_over (int lev);
    void share_volumes ();
    void deposit (int lev, amrex::MultiFab& amount);
    // For run.debug_cells: open cells that found too little volume to merge with, and cells the safety floors changed.
    void list_stranded () const;
    // With `lost`, the first cells with a NaN instead, and it returns where the first one is.
    std::string list_floored (int lev, bool lost);
    amrex::Real compute_dt ();
    void advance (amrex::Real dt);

    struct Totals { double mass = 0, energy = 0, mz = 0, gas = 0, above = 0, air = 0; };
    Totals totals () const;
    double plane_flow () const;
    void locate_probes ();
    void write_probes ();
    void write_diag (amrex::Real dt);
    WallCells wall_cells (int lev, amrex::MFIter const& mfi, amrex::Real dt) const;
    // Friction on the bullet along z, its torque, friction on everything else along z, and heat into the bullet and into the rest.
    std::array<double, 5> wall_loads (amrex::Real dt) const;
    // What the gas gives the bullet along z over the coming step, by pressure and friction.
    double bullet_impulse (amrex::Real dt) const;
    void build_surface ();
    void locate_surface ();
    void write_surface ();
    // Up to z1; no cells at all without a can.
    CanCells can_cells (int lev, amrex::Real z1) const;
    void open_records ();
    void write_records (amrex::Real dt);
    // Moves the heat gathered per cell into the 1 mm bins, which outlive the grids.
    void bank_heat ();
    void write_heat ();
    void write_slice ();
    std::ofstream open_frame (std::string const& kind, amrex::Geometry const& g, amrex::Box const& region, std::string& path) const;
    void write_field (char const* kind, std::vector<amrex::Real> const& box, int level, bool gas = false) const;
    // Needs filled ghosts and the last step's dt; 0 before the first step.
    void write_wall_flux (amrex::Real dt) const;
    // Everything recorded so far is on disk, or the run stops.
    void flush_records ();
    void write_checkpoint ();
    void clear_checkpoints () const;
    void read_checkpoint ();

    std::vector<Level> m_lev;
    Eos m_eos;
    Turb m_turb;
    Wall m_wall;
    Rifling m_rifling;
    Solid m_solid;
    Bullet m_bullet;
    std::vector<Probe> m_probes;
    std::vector<Region> m_regions;
    std::vector<Zone> m_zones;
    amrex::Gpu::DeviceVector<ProbeCell> m_probe_cells;

    amrex::Array<std::string, 3> m_bc_lo, m_bc_hi;
    amrex::GpuArray<amrex::Real, NCONS> m_amb, m_inflow;
    amrex::Real m_inflow_r = 0;
    amrex::Real m_p0 = 101325, m_T0 = 300, m_Y0 = 0;
    amrex::Real m_rho_min = 1e-6, m_p_min = 1.0;

    Json m_handoff;
    bool m_has_handoff = false;
    amrex::Real m_muzzle_z = 0, m_bore_r = 0;

    // The clock and the times it is compared with are double in every build: late in a run a float cannot hold a step of tens of nanoseconds.
    double m_time = 0, m_stop = 0, m_slice_dt = -1;
    amrex::Real m_cfl = 0.5, m_plane_z = 0, m_wall_limit = -1;
    int m_max_step = 1000000000, m_diag_int = 100, m_limiter = 1, m_step = 0, m_nslice = 0;
    // Compact 3D output: every m_field_dt up to m_field_switch, then every m_field_dt_late.
    std::vector<amrex::Real> m_field_box;
    double m_field_dt = 4e-5, m_field_dt_late = 2.5e-4, m_field_switch = 1e-3;
    int m_field_level = 0, m_nfield = 0;
    // Also the gas in that box, and the heat going into the can's walls on the cells of m_wall_level.
    bool m_field_gas = false;
    int m_wall_level = 0;
    // A larger, coarser box around it, written at the same times.
    std::vector<amrex::Real> m_wide_box;
    int m_wide_level = 0;
    bool m_rk2 = false, m_still = false;
    int m_flux = FLUX_HYBRID;
    // Wall seconds between checkpoints; run.restart continues from the one in run.out.
    amrex::Real m_chk_wall = 600;
    bool m_restart = false, m_debug = false;
    int m_dumps = 0;
    // The bullet base position that releases the until_exit zones.
    amrex::Real m_drop_z = 1e30;
    bool m_dropped = false;
    double m_next_slice = 0, m_next_field = 0;
    amrex::Real m_last_dt = 0;
    double m_impulse = 0;
    // What set the last time step: the place, its cell size, and the step the gas alone would have allowed.
    struct Limit { amrex::Real x[3] = {}, h = 0, gas_dt = 0; } m_limit;
    amrex::Long m_fixes = 0;
    std::string m_out = "runs/out";
    std::ofstream m_probe_file, m_diag_file, m_surface_file;
    // A closed cylinder that records the passing sound every m_surf_dt: radius, back, front and point spacing.
    amrex::Real m_surf_r = 0, m_surf_z0 = 0, m_surf_z1 = 0, m_surf_h = 0.008;
    double m_surf_dt = 5e-6, m_next_surf = 0;
    std::vector<std::array<double, 7>> m_surf;
    amrex::Gpu::DeviceVector<SurfacePoint> m_surf_cells;
    // Live values every dt: chambers are z ranges ahead of the muzzle inside radius r; z0 is the can's rear face.
    struct Record {
        bool on = false, can = false;
        // front: outside air is weighed up to here. It lies behind any front vents, so what they let back in can't pass for an intake.
        double dt = 5e-6;
        amrex::Real r = 0.025, z0 = 0, front = 0;
        std::vector<std::string> names;
        std::vector<amrex::Real> edges;
        // The roomiest point of each chamber; pressure is averaged over the 2 mm around it.
        std::vector<amrex::GpuArray<amrex::Real, 3>> spots;
    } m_rec;
    static constexpr amrex::Real BIN = 1e-3;
    int m_bin_r = 0, m_bin_z = 0;
    // Energy, coefficient and area for each part, z and r bin.
    std::vector<double> m_bins;
    double m_next_rec = 0;
    std::vector<std::pair<std::string, std::ofstream>> m_tables;
    double m_slice_late = -1, m_slice_switch = 1e30;
};
