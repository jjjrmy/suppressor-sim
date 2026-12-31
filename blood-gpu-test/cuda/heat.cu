// 3D heat, 7-point stencil: same algorithm, layout, index types and block shape as the Blood version.
#include <cstdint>
#include "host.h"

extern "C" __global__ void heat_step(const double* u, double* w, uint32_t n, double r) {
    uint32_t i = blockIdx.x * blockDim.x + threadIdx.x;
    uint32_t j = blockIdx.y * blockDim.y + threadIdx.y;
    uint32_t k = blockIdx.z * blockDim.z + threadIdx.z;
    if (i == 0 || j == 0 || k == 0 || i + 1 >= n || j + 1 >= n || k + 1 >= n) return;
    uint64_t sy = n, sz = sy * sy;
    uint64_t c = i + sy * j + sz * k;
    double u0 = u[c];
    double sum = (u[c - 1] + u[c + 1]) + (u[c - sy] + u[c + sy]) + (u[c - sz] + u[c + sz]);
    w[c] = u0 + r * (sum - 6.0 * u0);
}

// heat N STEPS_PER_BATCH BATCHES SIN_TABLE OUT|-
int main(int argc, char** argv) {
    uint64_t n = atoll(argv[1]), per = atoll(argv[2]), batches = atoll(argv[3]);
    std::vector<double> s = read_doubles(argv[4]), host;
    host.reserve(n * n * n);
    for (uint64_t k = 0; k < n; k++) for (uint64_t j = 0; j < n; j++) for (uint64_t i = 0; i < n; i++)
        host.push_back(s[i] * s[j] * s[k]);
    double *a = upload(host), *b = upload(host);
    dim3 grid((n + 31) / 32, (n + 7) / 8, n), block(32, 8, 1);
    for (uint64_t q = 0; q < batches; q++) {
        CK(cudaDeviceSynchronize());
        double t0 = now_ms();
        for (uint64_t t = 0; t < per; t++) { heat_step<<<grid, block>>>(a, b, (uint32_t)n, 0.1); std::swap(a, b); }
        CK(cudaDeviceSynchronize());
        printf("batch %lu ms_per_step %.6f\n", q, (now_ms() - t0) / per);
    }
    if (argv[5][0] != '-') dump(argv[5], a, n * n * n);
}
