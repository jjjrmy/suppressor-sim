#pragma once
#include "Eos.H"
#include <AMReX_Array4.H>
#include <AMReX_Algorithm.H>

enum Limiter { LIM_MINMOD = 0, LIM_VANLEER, LIM_NONE };

AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
amrex::Real limited_slope (amrex::Real a, amrex::Real b, int lim) noexcept
{
    if (a * b <= 0 || lim == LIM_NONE) { return 0; }
    if (lim == LIM_MINMOD) { return std::abs(a) < std::abs(b) ? a : b; }
    return 2 * a * b / (a + b);
}

AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
void cons_to_prim (amrex::Real const* U, amrex::Real* q, Eos const& eos,
                   amrex::Real rho_min, amrex::Real p_min) noexcept
{
    const amrex::Real rho = amrex::max(U[URHO], rho_min);
    q[QRHO] = rho;
    q[QU] = U[UMX] / rho;
    q[QV] = U[UMY] / rho;
    q[QW] = U[UMZ] / rho;
    q[QY] = amrex::min(amrex::max(U[UY] / rho, amrex::Real(0)), amrex::Real(1));
    const amrex::Real ke = amrex::Real(0.5) * rho * (q[QU]*q[QU] + q[QV]*q[QV] + q[QW]*q[QW]);
    q[QK] = amrex::max(U[UK] / rho, amrex::Real(0));
    q[QEPS] = amrex::max(U[UEPS] / rho, amrex::Real(0));
    q[QA] = amrex::min(amrex::max(U[UA] / rho, amrex::Real(0)), amrex::Real(1));
    q[QP] = amrex::max(eos.pressure(rho, U[UE] - ke - rho * q[QK], q[QY]), p_min);
}

AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
void prim_to_cons (amrex::Real const* q, amrex::Real* U, Eos const& eos) noexcept
{
    U[URHO] = q[QRHO];
    U[UMX] = q[QRHO] * q[QU];
    U[UMY] = q[QRHO] * q[QV];
    U[UMZ] = q[QRHO] * q[QW];
    U[UE] = eos.rho_e(q[QRHO], q[QP], q[QY])
          + amrex::Real(0.5) * q[QRHO] * (q[QU]*q[QU] + q[QV]*q[QV] + q[QW]*q[QW]) + q[QRHO] * q[QK];
    U[UY] = q[QRHO] * q[QY];
    U[UK] = q[QRHO] * q[QK];
    U[UEPS] = q[QRHO] * q[QEPS];
    U[UA] = q[QRHO] * q[QA];
}

// Whether a cell is beyond repair: the floors turn each of these NaNs into a NaN energy. Friction sets eps anew and nothing depends on the
// share of outside air, so a run can outlive a NaN in those.
AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
bool is_lost (amrex::Real const* U) noexcept
{
    for (int m = URHO; m <= UK; ++m) { if (amrex::isnan(U[m])) { return true; } }
    return false;
}

// HLLC with Einfeldt wave speeds, so the star states stay positive.
AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
void hllc (amrex::Real const* l, amrex::Real const* r, int d, amrex::Real* F, Eos const& eos) noexcept
{
    using amrex::Real;
    const int n = QU + d;
    const Real cl2 = eos.sound2(l[QRHO], l[QP], l[QY]);
    const Real cr2 = eos.sound2(r[QRHO], r[QP], r[QY]);
    const Real wl = std::sqrt(l[QRHO]), wr = std::sqrt(r[QRHO]), wi = 1 / (wl + wr);
    const Real un = (wl * l[n] + wr * r[n]) * wi;
    const Real du = r[n] - l[n];
    const Real c = std::sqrt((wl * cl2 + wr * cr2) * wi + amrex::Real(0.5) * wl * wr * wi * wi * du * du);
    const Real SL = amrex::min(l[n] - std::sqrt(cl2), un - c);
    const Real SR = amrex::max(r[n] + std::sqrt(cr2), un + c);

    Real const* s = (SL >= 0) ? l : r;
    Real S = 0, SM = 0;
    bool star = false;
    if (SL < 0 && SR > 0) {
        const Real ml = l[QRHO] * (SL - l[n]), mr = r[QRHO] * (SR - r[n]);
        SM = (r[QP] - l[QP] + ml * l[n] - mr * r[n]) / (ml - mr);
        star = true;
        s = (SM >= 0) ? l : r;
        S = (SM >= 0) ? SL : SR;
    }
    Real U[NCONS];
    prim_to_cons(s, U, eos);
    for (int m = 0; m < NCONS; ++m) { F[m] = U[m] * s[n]; }
    F[UMX + d] += s[QP];
    F[UE] += s[QP] * s[n];
    if (star) {
        const Real fac = s[QRHO] * (S - s[n]) / (S - SM);
        Real Us[NCONS];
        Us[URHO] = fac;
        Us[UMX] = fac * s[QU];
        Us[UMY] = fac * s[QV];
        Us[UMZ] = fac * s[QW];
        Us[UMX + d] = fac * SM;
        Us[UE] = fac * (U[UE] / s[QRHO] + (SM - s[n]) * (SM + s[QP] / (s[QRHO] * (S - s[n]))));
        Us[UY] = fac * s[QY];
        Us[UK] = fac * s[QK];
        Us[UEPS] = fac * s[QEPS];
        Us[UA] = fac * s[QA];
        for (int m = 0; m < NCONS; ++m) { F[m] += S * (Us[m] - U[m]); }
    }
}

// HLL with the wave speeds of OpenFOAM's Kurganov flux. It smears shear layers, so the hybrid uses it only in strong shocks.
AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
void hll (amrex::Real const* l, amrex::Real const* r, int d, amrex::Real* F, Eos const& eos) noexcept
{
    using amrex::Real;
    const int n = QU + d;
    const Real cl = std::sqrt(eos.sound2(l[QRHO], l[QP], l[QY])), cr = std::sqrt(eos.sound2(r[QRHO], r[QP], r[QY]));
    const Real ap = amrex::max(l[n] + cl, r[n] + cr, Real(0)), am = amrex::min(l[n] - cl, r[n] - cr, Real(0));
    Real Ul[NCONS], Ur[NCONS];
    prim_to_cons(l, Ul, eos);
    prim_to_cons(r, Ur, eos);
    for (int m = 0; m < NCONS; ++m) {
        Real fl = Ul[m] * l[n], fr = Ur[m] * r[n];
        if (m == UMX + d) { fl += l[QP]; fr += r[QP]; }
        if (m == UE) { fl += l[QP] * l[n]; fr += r[QP] * r[n]; }
        F[m] = (ap * fl - am * fr + ap * am * (Ur[m] - Ul[m])) / (ap - am);
    }
}

enum Flux { FLUX_HYBRID = 0, FLUX_HLLC, FLUX_HLL };

// How much HLL a cell needs, from the pressures on either side of it and how fast the gas there moves apart. HLLC alone lets a
// strong shock that lies along the grid break up into fingers (the carbuncle, Quirk 1994). A pressure ratio of 2 starts the blend, 3 completes it.
AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
amrex::Real shock_strength (amrex::Real below, amrex::Real above, amrex::Real apart) noexcept
{
    if (apart >= 0) { return 0; }
    return amrex::min(amrex::max(amrex::max(below, above) / amrex::min(below, above) - 2, amrex::Real(0)), amrex::Real(1));
}

// Exact Riemann pressure at a slip wall; un is the gas speed into the wall, relative to it.
// A Noble-Abel gas obeys the ideal-gas jump and isentrope relations in the volume the molecules leave free, 1/rho - b.
AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
amrex::Real wall_pressure (amrex::Real const* q, amrex::Real un, Eos const& eos) noexcept
{
    using amrex::Real;
    const Real g = eos.gamma(q[QY]);
    const Real rho = q[QRHO] / (1 - eos.mix(q[QY]).b * q[QRHO]);
    const Real c2 = g * q[QP] / rho;
    if (un >= 0) {
        const Real h = amrex::Real(0.5) * (g + 1) * un;
        return q[QP] + amrex::Real(0.5) * rho * un * (h + std::sqrt(h * h + 4 * c2));
    }
    const Real x = 1 + amrex::Real(0.5) * (g - 1) * un / std::sqrt(c2);
    return x > 0 ? q[QP] * std::pow(x, 2 * g / (g - 1)) : Real(0);
}
