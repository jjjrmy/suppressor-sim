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

if(WIN32 AND AMReX_GPU_BACKEND STREQUAL "CUDA")
  # nvcc's code for an unused part of AMReX doesn't compile with Visual Studio. AMReX has since removed that part (amrex#6401).
  set(amrex_patch PATCH_COMMAND git apply ${CMAKE_CURRENT_SOURCE_DIR}/patches/amrex-cuda-windows.patch UPDATE_DISCONNECTED 1
                  GIT_CONFIG core.autocrlf=false)
endif()

if(WIN32)
  # Windows' maths header leaves out M_PI without the first. The others silence advice against standard functions, which AMReX gets hundreds of times.
  add_compile_definitions(_USE_MATH_DEFINES _CRT_SECURE_NO_WARNINGS _CRT_NONSTDC_NO_WARNINGS)
  # Without these, Visual Studio compiles the files of a project one at a time.
  set(CMAKE_VS_GLOBALS UseMultiToolTask=true EnforceProcessCountAcrossBuilds=true)
  if(CMAKE_CXX_COMPILER_ID STREQUAL "Clang")
    # Its OpenMP library is in the folder beside the compiler's, where CMake doesn't look by itself.
    cmake_path(GET CMAKE_CXX_COMPILER PARENT_PATH llvm_bin)
    cmake_path(GET llvm_bin PARENT_PATH llvm)
    list(APPEND CMAKE_PREFIX_PATH ${llvm})
  endif()
endif()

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
if(NOT MSVC)
  target_compile_options(ssim_solver PRIVATE $<$<COMPILE_LANGUAGE:CXX>:-fno-math-errno -fno-trapping-math>)
elseif(CMAKE_CXX_COMPILER_ID STREQUAL "Clang")
  target_compile_options(ssim_solver PRIVATE $<$<COMPILE_LANGUAGE:CXX>:/clang:-fno-math-errno /clang:-fno-trapping-math>)
else()
  target_compile_options(ssim_solver PRIVATE $<$<COMPILE_LANGUAGE:CXX>:/bigobj>)
endif()
if(WIN32)
  # As much stack as on Linux, and the program beside CMakeCache.txt and not in a folder of its own.
  target_link_options(ssim_solver PRIVATE $<HOST_LINK:LINKER:/STACK:8388608>)
  set_target_properties(ssim_solver PROPERTIES RUNTIME_OUTPUT_DIRECTORY $<1:${CMAKE_BINARY_DIR}>)
  if(AMReX_OMP AND CMAKE_CXX_COMPILER_ID STREQUAL "Clang")
    # Windows looks for a DLL beside the program, and not in the compiler's folder.
    add_custom_command(TARGET ssim_solver POST_BUILD
      COMMAND ${CMAKE_COMMAND} -E copy_if_different ${llvm_bin}/libomp.dll $<TARGET_FILE_DIR:ssim_solver>)
  endif()
endif()
if(AMReX_GPU_BACKEND STREQUAL "CUDA")
  target_compile_features(ssim_solver PRIVATE cuda_std_20)
  setup_target_for_cuda_compilation(ssim_solver)
endif()
