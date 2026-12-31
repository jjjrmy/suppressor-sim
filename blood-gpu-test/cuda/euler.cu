// 3D compressible Euler, MUSCL (van Leer) + HLLC: same algorithm, layout, operation order,
// index types and block shape as the Blood version. BOUNDS=1 adds a trap on every load index.
#include <cstdint>
#include "host.h"

struct Prim { double r, u, v, w, p; };
struct Flux { double m, x, y, z, e; };
#define DEV static __device__ __forceinline__

DEV double rd(const double* q, uint64_t i, uint64_t len) {
#if BOUNDS
    if (i >= len) __trap();
#endif
    return q[i];
}
DEV Prim load(const double* q, uint64_t nc, uint64_t c) {
    uint64_t len = 5 * nc;
    double r = rd(q, c, len), mx = rd(q, nc + c, len), my = rd(q, 2 * nc + c, len);
    double mz = rd(q, 3 * nc + c, len), e = rd(q, 4 * nc + c, len);
    double ir = 1.0 / r, u = mx * ir, v = my * ir, w = mz * ir;
    return {r, u, v, w, 0.4 * (e - 0.5 * (mx * u + my * v + mz * w))};
}
#if GUARD
DEV double half_(double a, double b) { double ab = a * b; bool ok = ab > 0.0; double num = ok ? ab : 0.0, den = ok ? a + b : 1.0; return num / den; }
#else
DEV double half_(double a, double b) { double ab = a * b; return ab > 0.0 ? ab / (a + b) : 0.0; }
#endif
DEV Prim hi_side(Prim m, Prim c, Prim p) {
    return {c.r + half_(c.r - m.r, p.r - c.r), c.u + half_(c.u - m.u, p.u - c.u), c.v + half_(c.v - m.v, p.v - c.v),
            c.w + half_(c.w - m.w, p.w - c.w), c.p + half_(c.p - m.p, p.p - c.p)};
}
DEV Prim lo_side(Prim m, Prim c, Prim p) {
    return {c.r - half_(c.r - m.r, p.r - c.r), c.u - half_(c.u - m.u, p.u - c.u), c.v - half_(c.v - m.v, p.v - c.v),
            c.w - half_(c.w - m.w, p.w - c.w), c.p - half_(c.p - m.p, p.p - c.p)};
}
DEV double lesser(double a, double b) { return a < b ? a : b; }
DEV double larger(double a, double b) { return a > b ? a : b; }
DEV Flux hllc(Prim l, Prim r) {
    double cl = sqrt(1.4 * l.p / l.r), cr = sqrt(1.4 * r.p / r.r);
    double sl = lesser(l.u - cl, r.u - cr), sr = larger(l.u + cl, r.u + cr);
    double ml = l.r * (sl - l.u), mr = r.r * (sr - r.u);
    double sm = (r.p - l.p + ml * l.u - mr * r.u) / (ml - mr);
    bool left = sm >= 0.0;
    Prim q = left ? l : r;
    double sk = left ? sl : sr, mk = left ? ml : mr;
    double s = left ? lesser(sl, 0.0) : larger(sr, 0.0);
    double e = q.p * 2.5 + 0.5 * q.r * (q.u * q.u + q.v * q.v + q.w * q.w);
    double d = mk / (sk - sm);
    double es = d * (e / q.r + (sm - q.u) * (sm + q.p / mk));
    double f = q.r * q.u;
    return {f + s * (d - q.r), f * q.u + q.p + s * (d * sm - q.r * q.u), f * q.v + s * (d * q.v - q.r * q.v),
            f * q.w + s * (d * q.w - q.r * q.w), (e + q.p) * q.u + s * (es - e)};
}
DEV Flux line(Prim a, Prim b, Prim c, Prim d, Prim e) {
    Flux lo = hllc(hi_side(a, b, c), lo_side(b, c, d));
    Flux hi = hllc(hi_side(b, c, d), lo_side(c, d, e));
    return {hi.m - lo.m, hi.x - lo.x, hi.y - lo.y, hi.z - lo.z, hi.e - lo.e};
}
DEV Prim rot_y(Prim q) { return {q.r, q.v, q.w, q.u, q.p}; }
DEV Prim rot_z(Prim q) { return {q.r, q.w, q.u, q.v, q.p}; }
DEV uint32_t down(uint32_t i, uint32_t by) { return i >= by ? i - by : 0; }
DEV uint32_t up(uint32_t i, uint32_t by, uint32_t n) { return i + by < n ? i + by : n - 1; }

extern "C" __global__ void euler_stage(const double* q0, const double* qi, double* qo, uint32_t nx, uint32_t ny,
                                       uint32_t nz, double dtdx, double a, double b) {
    uint32_t i = blockIdx.x * blockDim.x + threadIdx.x;
    uint32_t j = blockIdx.y * blockDim.y + threadIdx.y;
    uint32_t k = blockIdx.z * blockDim.z + threadIdx.z;
    if (i >= nx || j >= ny || k >= nz) return;
    uint64_t sy = nx, sz = sy * ny, nc = sz * nz;
    uint64_t x0 = i, y0 = sy * j, z0 = sz * k, c = x0 + y0 + z0, len = 5 * nc;
    Prim qc = load(qi, nc, c);
    Flux fx = line(load(qi, nc, down(i, 2) + y0 + z0), load(qi, nc, down(i, 1) + y0 + z0), qc,
                   load(qi, nc, up(i, 1, nx) + y0 + z0), load(qi, nc, up(i, 2, nx) + y0 + z0));
    Flux fy = line(rot_y(load(qi, nc, x0 + sy * down(j, 2) + z0)), rot_y(load(qi, nc, x0 + sy * down(j, 1) + z0)), rot_y(qc),
                   rot_y(load(qi, nc, x0 + sy * up(j, 1, ny) + z0)), rot_y(load(qi, nc, x0 + sy * up(j, 2, ny) + z0)));
    Flux fz = line(rot_z(load(qi, nc, x0 + y0 + sz * down(k, 2))), rot_z(load(qi, nc, x0 + y0 + sz * down(k, 1))), rot_z(qc),
                   rot_z(load(qi, nc, x0 + y0 + sz * up(k, 1, nz))), rot_z(load(qi, nc, x0 + y0 + sz * up(k, 2, nz))));
    qo[c] = a * rd(q0, c, len) + b * (rd(qi, c, len) - dtdx * (fx.m + fy.m + fz.m));
    qo[nc + c] = a * rd(q0, nc + c, len) + b * (rd(qi, nc + c, len) - dtdx * (fx.x + fy.z + fz.y));
    qo[2 * nc + c] = a * rd(q0, 2 * nc + c, len) + b * (rd(qi, 2 * nc + c, len) - dtdx * (fx.y + fy.x + fz.z));
    qo[3 * nc + c] = a * rd(q0, 3 * nc + c, len) + b * (rd(qi, 3 * nc + c, len) - dtdx * (fx.z + fy.y + fz.x));
    qo[4 * nc + c] = a * rd(q0, 4 * nc + c, len) + b * (rd(qi, 4 * nc + c, len) - dtdx * (fx.e + fy.e + fz.e));
}

extern "C" __global__ void euler_init(double* q, uint32_t nx, uint32_t ny, uint32_t nz, uint32_t kind) {
    uint32_t i = blockIdx.x * blockDim.x + threadIdx.x;
    uint32_t j = blockIdx.y * blockDim.y + threadIdx.y;
    uint32_t k = blockIdx.z * blockDim.z + threadIdx.z;
    if (i >= nx || j >= ny || k >= nz) return;
    uint64_t sy = nx, nc = sy * ny * nz, c = i + sy * (j + (uint64_t)ny * k);
    if (kind == 4) {
        double x = (i + 0.5) / nx, y = (j + 0.5) / ny, z = (k + 0.5) / nz;
        double r = 1.0 + 0.3 * x + 0.2 * y * y + 0.1 * z, u = 0.1 + 0.2 * x * y + 0.1 * z;
        double v = 0.2 * z - 0.1 * x - 0.1 * y, w = 0.1 * y + 0.1 * x * z;
        q[c] = r; q[nc + c] = r * u; q[2 * nc + c] = r * v; q[3 * nc + c] = r * w;
        q[4 * nc + c] = (1.0 + 0.2 * x + 0.1 * y + 0.3 * z * z) * 2.5 + 0.5 * r * (u * u + v * v + w * w);
        return;
    }
    bool inside;
    if (kind == 0) inside = 2 * i < nx;
    else if (kind == 1) inside = 2 * j < ny;
    else if (kind == 2) inside = 2 * k < nz;
    else {
        double x = (i + 0.5) / nx - 0.45, y = (j + 0.5) / ny - 0.5, z = (k + 0.5) / nz - 0.55;
        inside = x * x + y * y + z * z < 0.04;
    }
    q[c] = inside ? 1.0 : 0.125;
    q[nc + c] = q[2 * nc + c] = q[3 * nc + c] = 0.0;
    q[4 * nc + c] = (inside ? 1.0 : 0.1) * 2.5;
}

// euler NX NY NZ KIND DTDX STEPS_PER_BATCH BATCHES OUT|-
int main(int argc, char** argv) {
    uint32_t nx = atoi(argv[1]), ny = atoi(argv[2]), nz = atoi(argv[3]), kind = atoi(argv[4]);
    double dtdx = atof(argv[5]);
    uint64_t per = atoll(argv[6]), batches = atoll(argv[7]), n = 5ull * nx * ny * nz;
    double *q0 = device_doubles(n), *q1 = device_doubles(n), *q2 = device_doubles(n);
    dim3 grid((nx + 31) / 32, (ny + 7) / 8, nz), block(32, 8, 1);
    euler_init<<<grid, block>>>(q0, nx, ny, nz, kind);
    for (uint64_t t = 0; t < batches; t++) {
        CK(cudaDeviceSynchronize());
        double t0 = now_ms();
        for (uint64_t s = 0; s < per; s++) {
            euler_stage<<<grid, block>>>(q0, q0, q1, nx, ny, nz, dtdx, 0.0, 1.0);
            euler_stage<<<grid, block>>>(q0, q1, q2, nx, ny, nz, dtdx, 0.5, 0.5);
            std::swap(q0, q2);
        }
        CK(cudaDeviceSynchronize());
        printf("batch %lu ms_per_step %.6f\n", t, (now_ms() - t0) / per);
    }
    if (argv[8][0] != '-') dump(argv[8], q0, n);
}
