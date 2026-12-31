// Host-side checks: sin table, heat eigenmode error, exact Sod error, file differences.
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
typedef std::vector<double> V;
static V rd(const char* p) {
    FILE* f = fopen(p, "rb"); if (!f) { perror(p); exit(1); }
    fseek(f, 0, SEEK_END); V v(ftell(f) / 8); rewind(f);
    if (fread(v.data(), 8, v.size(), f) != v.size()) exit(1);
    fclose(f); return v;
}
static const double G = 1.4;
static void side(double p, double r, double pk, double& f, double& d) {
    double a = sqrt(G * pk / r);
    if (p > pk) { double A = 2 / ((G + 1) * r), B = (G - 1) / (G + 1) * pk, s = sqrt(A / (p + B)); f = (p - pk) * s; d = s * (1 - (p - pk) / (2 * (p + B))); }
    else { double x = pow(p / pk, (G - 1) / (2 * G)); f = 2 * a / (G - 1) * (x - 1); d = pow(p / pk, -(G + 1) / (2 * G)) / (r * a); }
}
static void sod(double x, double t, double& r, double& u, double& p) {  // left (1,0,1), right (0.125,0,0.1), split 0.5
    static double ps = 0, us;
    if (ps == 0) { ps = 0.3; for (int i = 0; i < 60; i++) { double a, b, c, d; side(ps, 1, 1, a, b); side(ps, 0.125, 0.1, c, d); ps -= (a + c) / (b + d); us = 0.5 * (c - a); } printf("exact p*=%.6f u*=%.6f\n", ps, us); }
    double s = (x - 0.5) / t, a = sqrt(G), as = a * pow(ps, (G - 1) / (2 * G)), g6 = (G - 1) / (G + 1);
    double sh = sqrt(G * 0.8) * sqrt((G + 1) / (2 * G) * ps / 0.1 + (G - 1) / (2 * G));
    if (s < -a) { r = 1; u = 0; p = 1; }
    else if (s < us - as) { u = 2 / (G + 1) * (a + s); double c = a - (G - 1) / 2 * u; r = pow(c / a, 2 / (G - 1)); p = pow(c / a, 2 * G / (G - 1)); }
    else if (s < us) { r = pow(ps, 1 / G); u = us; p = ps; }
    else if (s < sh) { r = 0.125 * (ps / 0.1 + g6) / (g6 * ps / 0.1 + 1); u = us; p = ps; }
    else { r = 0.125; u = 0; p = 0.1; }
}
int main(int c, char** v) {
    if (!strcmp(v[1], "table")) {  // table N OUT
        int n = atoi(v[2]); V s(n); for (int i = 0; i < n; i++) s[i] = (i == 0 || i == n - 1) ? 0 : sin(M_PI * i / (n - 1));
        FILE* f = fopen(v[3], "wb"); fwrite(s.data(), 8, n, f); fclose(f);
    } else if (!strcmp(v[1], "heat")) {  // heat N STEPS FILE
        int n = atoi(v[2]); V a = rd(v[4]); double lam = pow(1 + 0.1 * 6 * (cos(M_PI / (n - 1)) - 1), atoi(v[3])), m = 0; size_t q = 0;
        for (int k = 0; k < n; k++) for (int j = 0; j < n; j++) for (int i = 0; i < n; i++) {
            double e = lam * sin(M_PI * i / (n - 1)) * sin(M_PI * j / (n - 1)) * sin(M_PI * k / (n - 1)); m = fmax(m, fabs(a[q++] - e)); }
        printf("heat N=%d amplitude=%.6f max_error_vs_discrete_exact=%.3e\n", n, lam, m);
    } else if (!strcmp(v[1], "sod")) {  // sod N T AXIS NX NY NZ FILE
        int n = atoi(v[2]), ax = atoi(v[4]); size_t d[3] = {(size_t)atoi(v[5]), (size_t)atoi(v[6]), (size_t)atoi(v[7])}; V q = rd(v[8]);
        size_t nc = d[0] * d[1] * d[2], st[3] = {1, d[0], d[0] * d[1]}; double t = atof(v[3]), er = 0, eu = 0, ep = 0, cross = 0;
        for (int i = 0; i < n; i++) { size_t b = i * st[ax]; double r = q[b], u = q[(1 + ax) * nc + b] / r, e = q[4 * nc + b], p = 0.4 * (e - 0.5 * r * u * u), R, U, P;
            sod((i + 0.5) / n, t, R, U, P); er += fabs(r - R) / n; eu += fabs(u - U) / n; ep += fabs(p - P) / n; }
        double mass = 0;
        for (size_t z = 0; z < d[2]; z++) for (size_t y = 0; y < d[1]; y++) for (size_t x = 0; x < d[0]; x++) {
            size_t id[3] = {x, y, z}, cc = x + d[0] * (y + d[1] * z); cross = fmax(cross, fabs(q[cc] - q[id[ax] * st[ax]])); mass += q[cc] / nc; }
        printf("sod n=%d axis=%d L1 rho=%.5e u=%.5e p=%.5e max_transverse_variation=%.2e mean_rho=%.15f\n", n, ax, er, eu, ep, cross, mass);
    } else if (!strcmp(v[1], "diff")) {  // diff A B
        V a = rd(v[2]), b = rd(v[3]); double m = 0, s = 0; size_t nd = 0; bool bad = a.size() != b.size();
        for (size_t i = 0; !bad && i < a.size(); i++) { if (!std::isfinite(a[i]) || !std::isfinite(b[i])) bad = true; m = fmax(m, fabs(a[i] - b[i])); s = fmax(s, fabs(a[i])); nd += memcmp(&a[i], &b[i], 8) != 0; }
        printf("diff %s %s: max_abs=%.3e (max value %.3f) different_bits=%zu of %zu%s\n", v[2], v[3], m, s, nd, a.size(), bad ? " BAD" : "");
    }
}
