#include <AMReX_ParmParse.H>
#include "Solver.H"
#include <AMReX.H>
#include <cstdio>
#include <exception>

int main (int argc, char* argv[])
{
#ifdef AMREX_USE_SYCL
    // The host measures the moving bullet (Geometry.cpp), so it must see the memory the grids are in.
    amrex::Initialize(argc, argv, true, amrex::MPI_COMM_WORLD, [] { amrex::ParmParse("amrex").add("the_arena_is_managed", 1); });
#else
    amrex::Initialize(argc, argv);
#endif
    int status = 0;
    try {
        // Each pass can only extend a level where the one below is already wide enough, so AMReX's default of 4 leaves long thin zones unfinished.
        int passes = 100;
        amrex::ParmParse("amr").queryAdd("max_grid_iterations", passes);
        Solver s;
        s.init();
        s.run();
    } catch (std::exception const& e) {
        std::fprintf(stderr, "ssim_solver: %s\n", e.what());
        status = 1;
    }
    amrex::Finalize();
    return status;
}
