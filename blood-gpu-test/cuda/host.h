#pragma once
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <utility>
#include <vector>
#define CK(x) do { cudaError_t e_ = (x); if (e_ != cudaSuccess) { fprintf(stderr, "%s: %s\n", #x, cudaGetErrorString(e_)); exit(1); } } while (0)
static double now_ms() {
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now().time_since_epoch()).count();
}
static std::vector<double> read_doubles(const char* path) {
    FILE* f = fopen(path, "rb"); if (!f) { perror(path); exit(1); }
    fseek(f, 0, SEEK_END); std::vector<double> v(ftell(f) / 8); rewind(f);
    if (fread(v.data(), 8, v.size(), f) != v.size()) exit(1);
    fclose(f); return v;
}
static double* device_doubles(size_t n) { double* p; CK(cudaMalloc(&p, n * 8)); return p; }
static double* upload(const std::vector<double>& h) {
    double* p = device_doubles(h.size()); CK(cudaMemcpy(p, h.data(), h.size() * 8, cudaMemcpyHostToDevice)); return p;
}
static void dump(const char* path, const double* p, size_t n) {
    std::vector<double> h(n); CK(cudaMemcpy(h.data(), p, n * 8, cudaMemcpyDeviceToHost));
    FILE* f = fopen(path, "wb"); fwrite(h.data(), 8, n, f); fclose(f);
}
