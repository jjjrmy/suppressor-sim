#include "Solver.H"
#include <AMReX_Print.H>
#include <AMReX_VisMF.H>
#include <chrono>
#include <filesystem>
#include <iomanip>
#include <thread>

using namespace amrex;
namespace fs = std::filesystem;

namespace {
std::string level_file (std::string const& dir, int lev, char const* what) { return dir + "/" + what + std::to_string(lev); }

// Drop what a run wrote after its last checkpoint, then go on appending.
void reopen (std::ofstream& f, std::string const& path, Long size)
{
    if (Long(fs::file_size(path)) < size) { amrex::Abort("restart: " + path + " is shorter than the checkpoint says"); }
    fs::resize_file(path, std::uintmax_t(size));
    f.open(path, std::ios::app | std::ios::binary);
}

// Windows refuses to move or delete what another program has open, such as a virus scanner, which is soon done with it.
template <class F> void insist (F const& change)
{
#ifdef _WIN32
    for (int tries = 0; tries < 100; ++tries) {
        try {
            change();
            return;
        } catch (fs::filesystem_error const&) { std::this_thread::sleep_for(std::chrono::milliseconds(100)); }
    }
#endif
    change();
}

void remove_path (std::string const& path) { insist([&] { fs::remove_all(path); }); }
}

void move_path (std::string const& from, std::string const& to) { insist([&] { fs::rename(from, to); }); }

void check_written (std::ofstream& f, std::string const& path)
{
    f.flush();
    if (!f) { amrex::Abort("could not write " + path + ". Is the disk full?"); }
}

void Solver::flush_records ()
{
    check_written(m_probe_file, m_out + "/probes.csv");
    check_written(m_diag_file, m_out + "/diag.csv");
    // Never opened without a recording surface, which is no error.
    if (m_surface_file.is_open() || !m_surface_file) { check_written(m_surface_file, m_out + "/surface.bin"); }
    for (auto& t : m_tables) { check_written(t.second, m_out + "/" + t.first); }
}

void Solver::clear_checkpoints () const
{
    for (char const* end : {"", ".old", ".tmp"}) { remove_path(m_out + "/checkpoint" + end); }
}

void Solver::write_checkpoint ()
{
    const std::string dir = m_out + "/checkpoint", tmp = dir + ".tmp", old = dir + ".old";
    remove_path(tmp);
    fs::create_directories(tmp);
    flush_records();
    write_heat();
    if (m_bullet.free) {
        std::ofstream f(tmp + "/bullet", std::ios::binary);
        f << std::setprecision(17) << m_bullet.released << ' ' << m_bullet.t0 << ' ' << m_bullet.z0 << ' ' << m_bullet.v0 << '\n';
        check_written(f, tmp + "/bullet");
    }
    if (m_rec.on) {
        std::ofstream f(tmp + "/heat", std::ios::binary);
        f.write(reinterpret_cast<char const*>(m_bins.data()), std::streamsize(m_bins.size() * sizeof(double)));
        check_written(f, tmp + "/heat");
    }
    for (int lev = 0; lev <= finest_level; ++lev) {
        MultiFab valid(m_lev[lev].U, amrex::make_alias, 0, NCONS);
        MultiFab out(boxArray(lev), DistributionMap(lev), NCONS, 0);
        MultiFab::Copy(out, valid, 0, 0, NCONS, 0);
        // AMReX checks the data as it writes it, but not its small index file. Reading that back does.
        VisMF::Write(out, level_file(tmp, lev, "U"));
        VisMF index(level_file(tmp, lev, "U"));
        if (m_turb.on) {
            VisMF::Write(m_lev[lev].rate, level_file(tmp, lev, "rate"));
            VisMF rates(level_file(tmp, lev, "rate"));
        }
    }
    {
        // Last, so a folder with a header is a whole checkpoint.
        std::ofstream f(tmp + "/header", std::ios::binary);
        f << std::setprecision(17) << "ssim-checkpoint-2 " << m_dropped << ' ' << NCONS << ' ' << finest_level << ' ' << int(m_turb.on) + 2 * int(m_wall.on) << '\n'
          << m_time << ' ' << m_step << ' ' << m_last_dt << ' ' << m_nslice << ' ' << m_nfield << ' '
          << m_next_slice << ' ' << m_next_field << ' ' << m_fixes << '\n'
          << fs::file_size(m_out + "/probes.csv") << ' ' << fs::file_size(m_out + "/diag.csv") << '\n';
        for (int lev = 0; lev <= finest_level; ++lev) { f << boxArray(lev).size() << ' ' << boxArray(lev).numPts() << '\n'; }
        f << (m_surf.empty() ? 0 : fs::file_size(m_out + "/surface.bin")) << ' ' << m_next_surf << '\n' << m_next_rec;
        for (auto const& t : m_tables) { f << ' ' << fs::file_size(m_out + "/" + t.first); }
        f << '\n';
        check_written(f, tmp + "/header");
    }
    // A whole checkpoint is there at every moment, as `checkpoint` or as `checkpoint.old`.
    if (fs::exists(dir)) {
        remove_path(old);
        move_path(dir, old);
    }
    move_path(tmp, dir);
    remove_path(old);
}

bool Solver::checkpoint_dropped () const
{
    const std::string dir = m_out + "/checkpoint";
    if (!fs::exists(dir) && fs::exists(dir + ".old")) { move_path(dir + ".old", dir); }
    std::ifstream f(m_out + "/checkpoint/header");
    std::string magic;
    bool dropped = false;
    f >> magic >> dropped;
    return dropped;
}

void Solver::read_checkpoint ()
{
    const std::string dir = m_out + "/checkpoint";
    std::ifstream f(dir + "/header");
    std::string magic;
    int ncons = 0, levels = 0;
    int models = 0;
    Long probe_size = 0, diag_size = 0, surface_size = 0;
    f >> magic >> m_dropped >> ncons >> levels >> models >> m_time >> m_step >> m_last_dt >> m_nslice >> m_nfield
      >> m_next_slice >> m_next_field >> m_fixes >> probe_size >> diag_size;
    if (!f || magic != "ssim-checkpoint-2") { amrex::Abort("restart: no usable checkpoint in " + dir); }
    if (ncons != NCONS) {
        amrex::Abort("restart: the checkpoint is from another solver version. It holds " + std::to_string(ncons) + " values per cell and this one needs "
                     + std::to_string(NCONS) + ". Go on with the solver that wrote it, or start the run again");
    }
    if (levels != finest_level || models != int(m_turb.on) + 2 * int(m_wall.on)) { amrex::Abort("restart: the checkpoint is from a different setup"); }
    for (int lev = 0; lev <= finest_level; ++lev) {
        Long boxes = 0, cells = 0;
        f >> boxes >> cells;
        if (!f || boxes != boxArray(lev).size() || cells != boxArray(lev).numPts()) { amrex::Abort("restart: the grid has changed since the checkpoint"); }
        MultiFab in(boxArray(lev), DistributionMap(lev), NCONS, 0);
        VisMF::Read(in, level_file(dir, lev, "U"));
        MultiFab::Copy(m_lev[lev].U, in, 0, 0, NCONS, 0);
        if (m_turb.on) { VisMF::Read(m_lev[lev].rate, level_file(dir, lev, "rate")); }
    }
    reopen(m_probe_file, m_out + "/probes.csv", probe_size);
    reopen(m_diag_file, m_out + "/diag.csv", diag_size);
    if (m_surf_r > 0 || m_rec.on) { f >> surface_size >> m_next_surf; }
    if (m_rec.on) {
        if (!(f >> m_next_rec)) { amrex::Abort("restart: the checkpoint has no live records"); }
        for (auto& t : m_tables) {
            Long size = -1;
            f >> size;
            if (size <= 0) { amrex::Abort("restart: the checkpoint has no " + t.first); }
            reopen(t.second, m_out + "/" + t.first, size);
        }
        std::ifstream h(dir + "/heat", std::ios::binary);
        if (!h.read(reinterpret_cast<char*>(m_bins.data()), std::streamsize(m_bins.size() * sizeof(double)))) { amrex::Abort("restart: the checkpoint has no wall heat"); }
    }
    if (m_bullet.free) {
        std::ifstream b(dir + "/bullet");
        if (!(b >> m_bullet.released >> m_bullet.t0 >> m_bullet.z0 >> m_bullet.v0)) { amrex::Abort("restart: the checkpoint has no bullet speed"); }
    }
    if (m_surf_r > 0) {
        if (!f || surface_size == 0) { amrex::Abort("restart: the checkpoint has no recording surface"); }
        reopen(m_surface_file, m_out + "/surface.bin", surface_size);
    }
    amrex::Print() << "restarted at step " << m_step << ", t " << m_time * 1e3 << " ms\n";
}
