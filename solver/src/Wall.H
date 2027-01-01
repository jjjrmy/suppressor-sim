#pragma once
#include "Kernels.H"
#include "Turbulence.H"
#include <bit>
#include <cstdint>

// Named, because CUDA kernels can't capture types from an unnamed namespace.
namespace cutcell {
constexpr int NS = 8;
constexpr std::uint64_t COL0 = 0x0101010101010101ULL, COL7 = COL0 << 7;

AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
int popcount (std::uint64_t w) noexcept
{
#if AMREX_DEVICE_COMPILE && defined(AMREX_USE_CUDA)
    return __popcll(w);
#elif defined(_MSC_VER) && !defined(__clang__)
    return std::popcount(w);
#else
    return __builtin_popcountll(w);
#endif
}
}

// Friction and heat loss on smooth walls: Spalding's law of the wall, which covers laminar to fully turbulent layers,
// with the van Driest transformation for fast gas and cold walls.
struct Wall {
    bool on = false;
    // Viscosity in Pa s; 0 means Sutherland's law for air, which the propellant gas follows closely enough.
    amrex::Real mu = 0;
    // Wall temperature in K; 0 means walls that take no heat.
    amrex::Real cold = 0;
    static constexpr amrex::Real KAPPA = 0.41, B = 5.2;

    AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
    amrex::Real viscosity (amrex::Real T) const noexcept {
        return mu > 0 ? mu : amrex::Real(1.458e-6) * T * std::sqrt(T) / (T + amrex::Real(110.4));
    }
    // Speed over friction speed, from the Reynolds number of the speed at a distance from the wall.
    AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
    static amrex::Real u_plus (amrex::Real re) noexcept {
        using amrex::Real;
        const Real e = std::exp(-KAPPA * B);
        Real u = amrex::min(std::sqrt(re), Real(1.5) + Real(2.2) * std::log1p(re / 6));
        for (int n = 0; n < 4; ++n) {
            const Real x = KAPPA * u, g = std::exp(x) - 1 - x - amrex::Real(0.5) * x * x;
            const Real y = u + e * (g - x * x * x / 6);
            u -= (u * y - re) / (y + u * (1 + e * KAPPA * g));
        }
        return u;
    }
    // Friction speed, shear stress, y+ and heat transfer coefficient for gas moving at ut along the wall, a distance y away.
    // taw is the temperature the gas would give an insulated wall.
    struct Law { amrex::Real speed, stress, yplus, h, taw; };
    AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
    Law law (amrex::Real const* q, Eos const& eos, amrex::Real ut, amrex::Real y) const noexcept {
        using amrex::Real;
        const auto mix = eos.mix(q[QY]);
        const Real cp = mix.cv + mix.R, T = eos.temperature(q[QRHO], q[QP], q[QY]), rise = Real(0.445) * ut * ut / cp;
        Law l;
        l.taw = T + rise;
        const Real tw = cold > 0 ? cold : l.taw, rw = eos.rho_pT(q[QP], tw, q[QY]), b = l.taw / tw - 1, a = rise / tw;
        // Van Driest: the speed weighted by the root of the density between the wall and here.
        auto root = [&] (Real s) { return 1 / std::sqrt(1 + b * s - a * s * s); };
        const Real f = (5 * root(Real(0.1127016654)) + 8 * root(Real(0.5)) + 5 * root(Real(0.8872983346))) / 18;
        const Real nu = viscosity(tw) / rw, u = amrex::max(ut, Real(1e-3)) * f;
        l.speed = u / u_plus(u * y / nu);
        l.yplus = l.speed * y / nu;
        l.stress = ut > Real(1e-3) ? rw * l.speed * l.speed : Real(0);
        l.h = 0;
        if (cold > 0) {
            // Kader's temperature profile for a Prandtl number of 0.7.
            const Real x = Real(0.7) * l.yplus, g = amrex::max(Real(0.01) * x * x * x * x / (1 + Real(1.715) * l.yplus), Real(1e-6));
            const Real tplus = x * std::exp(-g) + (Real(2.12) * std::log1p(l.yplus) + Real(3.73)) * std::exp(-1 / g);
            // f again: van Driest weights the temperature by the root of the density just like the speed.
            l.h = rw * cp * l.speed * f / tplus;
        }
        return l;
    }
};

// Rifling, too shallow for the grid: the bore wall resists gas that crosses the grooves, as a wall as rough as they are deep.
struct Rifling {
    // Radians per metre, positive for a right-hand twist, the groove depth, and the bore it covers. No depth means none.
    amrex::Real twist = 0, depth = 0, radius = 0, z0 = 0, z1 = 0;
};

// What friction does in one cut cell. Impulses are per cell volume, like the conserved state.
struct Friction {
    amrex::Real still[3] = {}, bullet[3] = {}, work = 0;
    // Heat into the wall that stands still and into the bullet, the coefficient behind the first, and that wall's outward area.
    amrex::Real heat = 0, bullet_heat = 0, h = 0, area[3] = {};
    // Turbulence production next to the wall, and the distance it applies to (0 without a wall).
    amrex::Real production = 0, y = 0;
};

// Splits a cut cell's wall into the part that stands still and the part on the bullet, and applies friction to each.
struct WallCells {
    Wall wall;
    Eos eos;
    amrex::Real rmin, pmin, h, dtdx, x0, y0, z0;
    amrex::Array4<amrex::Real const> U, v0, v1, ax, ay, az;
    amrex::Array4<std::uint64_t const> bits;
    // The bullet's axial range, reach and motion; reach < 0 means there is none here.
    amrex::Real reach = -1, back = 0, front = 0, speed = 0, spin = 0;
    Rifling rifling = {};

    AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
    void still_wall (int i, int j, int k, amrex::Real* A) const noexcept {
        using cutcell::popcount;
        int n[6] = {};
        for (int z = 0; z < 8; ++z) {
            const std::uint64_t c = bits(i,j,k,z);
            n[0] += popcount((bits(i-1,j,k,z) >> 7) & c & cutcell::COL0);
            n[1] += popcount((c >> 7) & bits(i+1,j,k,z) & cutcell::COL0);
            n[2] += popcount((bits(i,j-1,k,z) >> 56) & c & 0xffULL);
            n[3] += popcount((c >> 56) & bits(i,j+1,k,z) & 0xffULL);
        }
        n[4] = popcount(bits(i,j,k-1,7) & bits(i,j,k,0));
        n[5] = popcount(bits(i,j,k,7) & bits(i,j,k+1,0));
        for (int d = 0; d < 3; ++d) { A[d] = (n[2*d] - n[2*d+1]) / amrex::Real(64); }
    }

    // Takes the bullet's share M out of a cell's wall area A.
    AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
    void split (int i, int j, int k, amrex::Real* A, amrex::Real* M) const noexcept {
        using amrex::Real;
        if (reach <= 0) { return; }
        const Real zc = z0 + (k + Real(0.5)) * h;
        if (zc > back && zc < front && std::hypot(x0 + (i + Real(0.5)) * h, y0 + (j + Real(0.5)) * h) < reach) {
            Real S[3];
            still_wall(i, j, k, S);
            for (int d = 0; d < 3; ++d) { M[d] = A[d] - S[d]; A[d] = S[d]; }
        }
    }

    // One wall with outward area A (in cell faces) moving at vel. q is the cell's own state.
    AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
    void rub (int i, int j, int k, amrex::Real const* q, amrex::Real vol, amrex::Real total, amrex::Real const* A, bool moving,
              amrex::Real* J, amrex::Real& work, amrex::Real& heat, amrex::Real& h_out, amrex::Real& cube, amrex::Real& yplus) const noexcept {
        using amrex::Real;
        const Real a = std::sqrt(A[0]*A[0] + A[1]*A[1] + A[2]*A[2]);
        if (a < Real(1e-6)) { return; }
        const Real n[3] = {A[0] / a, A[1] / a, A[2] / a};
        const Real wide = amrex::Real(0.5) * (std::abs(n[0]) + std::abs(n[1]) + std::abs(n[2]));
        const Real centre = amrex::min(amrex::max((vol - Real(0.5)) / total, -wide), wide);
        Real p[NPRIM], y = amrex::min(vol / (2 * total), wide);
        for (int m = 0; m < NPRIM; ++m) { p[m] = q[m]; }
        if (vol < Real(0.5)) {
            // A sliver's state belongs to the cells it merges with, so the next cell off the wall says more.
            const Real top = amrex::max(std::abs(n[0]), std::abs(n[1]), std::abs(n[2])) / 2;
            int o[3];
            for (int d = 0; d < 3; ++d) { o[d] = n[d] > top ? -1 : n[d] < -top ? 1 : 0; }
            if (v1(i+o[0],j+o[1],k+o[2]) >= Real(0.5)) {
                Real u[NCONS];
                for (int m = 0; m < NCONS; ++m) { u[m] = U(i+o[0],j+o[1],k+o[2],m); }
                cons_to_prim(u, p, eos, rmin, pmin);
                y = centre - n[0] * o[0] - n[1] * o[1] - n[2] * o[2];
            }
            y = amrex::max(y, Real(0.25));
        }
        Real vel[3] = {};
        if (moving) {
            vel[0] = -spin * (y0 + (j + Real(0.5) + n[1] * centre) * h);
            vel[1] = spin * (x0 + (i + Real(0.5) + n[0] * centre) * h);
            vel[2] = speed;
        }
        Real t[3], un = 0, ut = 0;
        for (int d = 0; d < 3; ++d) { t[d] = p[QU+d] - vel[d]; un += t[d] * n[d]; }
        for (int d = 0; d < 3; ++d) { t[d] -= un * n[d]; ut += t[d] * t[d]; }
        ut = std::sqrt(ut);
        const auto l = wall.law(p, eos, ut, y * h);
        const Real mass = p[QRHO] * amrex::max(vol, Real(0.5));
        // Implicit in the speed, so friction can stop thin gas but never reverse it.
        const Real push = l.stress * a * dtdx, f = push > 0 ? push / (ut + push / mass) : Real(0);
        for (int d = 0; d < 3; ++d) { J[d] = -f * t[d]; work += J[d] * vel[d]; }
        if (wall.cold > 0) {
            const auto mix = eos.mix(p[QY]);
            const Real pass = l.h * a * dtdx;
            h_out = pass / (1 + pass / (mass * (mix.cv + mix.R)));
            heat = h_out * (l.taw - wall.cold);
        }
        cube += a * l.speed * l.speed * l.speed;
        if (!moving && rifling.depth > 0) { groove(i, j, k, p, n, a, y * h, mass, J, cube); }
        yplus = amrex::max(yplus, l.yplus);
    }

    // Nikuradse's rough-wall law for the speed across the grooves. They stand still, so they do no work.
    AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
    void groove (int i, int j, int k, amrex::Real const* p, amrex::Real const* n, amrex::Real a, amrex::Real y, amrex::Real mass,
                 amrex::Real* J, amrex::Real& cube) const noexcept {
        using amrex::Real;
        const Real x = x0 + (i + Real(0.5)) * h, yy = y0 + (j + Real(0.5)) * h, z = z0 + (k + Real(0.5)) * h, r = std::hypot(x, yy);
        if (z < rifling.z0 || z > rifling.z1 || r > rifling.radius + h || r < Real(0.25) * h || std::abs(n[2]) > Real(0.5)) { return; }
        const Real slope = rifling.twist * rifling.radius, c = 1 / std::sqrt(1 + slope * slope), s = slope * c;
        const Real across[3] = {-c * yy / r, c * x / r, -s};
        const Real ut = p[QU] * across[0] + p[QV] * across[1] + p[QW] * across[2], fast = std::abs(ut);
        const Real friction = fast * Wall::KAPPA / std::log1p(30 * y / rifling.depth);
        const Real push = p[QRHO] * friction * friction * a * dtdx, f = push > 0 ? push / (fast + push / mass) : Real(0);
        for (int d = 0; d < 3; ++d) { J[d] -= f * ut * across[d]; }
        cube += a * friction * friction * friction;
    }

    AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
    Friction operator() (int i, int j, int k, amrex::Real const* q) const noexcept {
        using amrex::Real;
        Friction out;
        Real A[3] = {ax(i,j,k) - ax(i+1,j,k), ay(i,j,k) - ay(i,j+1,k), az(i,j,k) - az(i,j,k+1)}, M[3] = {};
        split(i, j, k, A, M);
        for (int d = 0; d < 3; ++d) { out.area[d] = A[d]; }
        const Real total = std::sqrt(A[0]*A[0] + A[1]*A[1] + A[2]*A[2]) + std::sqrt(M[0]*M[0] + M[1]*M[1] + M[2]*M[2]);
        if (total < Real(1e-6)) { return out; }
        const Real vol = v1(i,j,k) > 0 ? v1(i,j,k) : v0(i,j,k);
        Real cube = 0, yplus = 0, unused = 0;
        rub(i, j, k, q, vol, total, A, false, out.still, out.work, out.heat, out.h, cube, yplus);
        rub(i, j, k, q, vol, total, M, true, out.bullet, out.work, out.bullet_heat, unused, cube, yplus);
        out.y = amrex::max(amrex::min(vol / (2 * total), Real(0.87)), Real(0.25)) * h;
        // Van Driest damping, for walls the gas passes too slowly to be turbulent.
        const Real damp = 1 - std::exp(-yplus / 26);
        out.production = cube / total / (Wall::KAPPA * out.y) * damp * damp;
        return out;
    }
};
