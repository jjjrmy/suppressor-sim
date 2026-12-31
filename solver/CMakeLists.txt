cmake_minimum_required(VERSION 3.25)

project(ssim_solver LANGUAGES CXX)

if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

set(AMReX_GPU_BACKEND NONE CACHE STRING "NONE for CPU, CUDA for NVIDIA GPUs, SYCL for Apple GPUs (with AdaptiveCpp as the compiler)")
option(AMReX_OMP "OpenMP threading (CPU builds)" ON)
option(AMReX_MPI "MPI" OFF)

if(AMReX_GPU_BACKEND STREQUAL "CUDA")
  if(NOT DEFINED CMAKE_CUDA_ARCHITECTURES AND NOT DEFINED ENV{CUDAARCHS})
    set(CMAKE_CUDA_ARCHITECTURES native CACHE STRING "Compute capability, such as 80")
  endif()
  enable_language(CUDA)
  # AMReX runs one thread per GPU, so the two can't be combined.
  set(AMReX_OMP OFF)
endif()

if(AMReX_GPU_BACKEND STREQUAL "SYCL")
  # Metal has no double precision.
  set(AMReX_PRECISION SINGLE CACHE STRING "" FORCE)
  set(AMReX_OMP OFF)
  # With C++20 modules on, Homebrew's LLVM headers and the macOS SDK each leave INFINITY and FLT_MAX to the other.
  add_compile_options(-fno-cxx-modules)
  # AMReX's SYCL code is written for Intel's compiler; the patch lets AdaptiveCpp build it and run it on Metal.
  set(amrex_patch PATCH_COMMAND git apply ${CMAKE_CURRENT_SOURCE_DIR}/patches/amrex-adaptivecpp.patch UPDATE_DISCONNECTED 1)
endif()

set(AMReX_SPACEDIM 3)
set(AMReX_PRECISION DOUBLE CACHE STRING "DOUBLE, or SINGLE for a GPU without double precision")
# The solver builds its own cut cells: AMReX's cannot move or hold several thin walls per cell.
set(AMReX_EB OFF)
set(AMReX_FORTRAN OFF)
set(AMReX_LINEAR_SOLVERS OFF)
set(AMReX_PARTICLES OFF)

include(FetchContent)

# Pinned by commit because a tag can be moved.
FetchContent_Declare(
  amrex
  GIT_REPOSITORY https://github.com/AMReX-Codes/amrex.git
  GIT_TAG db5d6cd20249c0a559d10361e5b5c05d45b3e9eb # 26.12
  ${amrex_patch}
)
FetchContent_MakeAvailable(amrex)

add_executable(ssim_solver
  src/main.cpp src/Solver.cpp src/Geometry.cpp src/Output.cpp src/Surface.cpp src/Record.cpp src/Checkpoint.cpp
  src/Solid.cpp src/Bullet.cpp src/Json.cpp
)
target_compile_features(ssim_solver PRIVATE cxx_std_20)
target_link_libraries(ssim_solver PRIVATE AMReX::amrex)
target_compile_options(ssim_solver PRIVATE $<$<COMPILE_LANGUAGE:CXX>:-fno-math-errno -fno-trapping-math>)
if(AMReX_GPU_BACKEND STREQUAL "CUDA")
  target_compile_features(ssim_solver PRIVATE cuda_std_20)
  setup_target_for_cuda_compilation(ssim_solver)
endif()
