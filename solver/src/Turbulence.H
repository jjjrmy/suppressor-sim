#pragma once
#include "Kernels.H"

// k-epsilon model for free-shear mixing, with Sarkar's compressibility correction (1991: extra dissipation eps * 2k/c^2). Walls produce turbulence
// only when friction is on. The total energy includes k, which keeps energy exactly conserved.
struct Turb {
    bool on = false;
    amrex::Real c_mu = 0.09, c1 = 1.44, c2 = 1.92, sigma_k = 1.0, sigma_e = 1.3;
    amrex::Real prandtl = 0.7, schmidt = 0.7, sarkar = 1.0;
    // Ambient turbulence, then the intensity and length scale given to gas that starts or enters moving.
    amrex::Real k0 = 0.1, nut0 = 1e-5, intensity = 0.05, length = 6e-4;
    amrex::Real k_min = 1e-8, eps_min = 1e-8;
    // The largest eddy, in m. Without a limit, still gas whose eps hits zero beside a sliver gets an endless viscosity.
    amrex::Real widest = 0.05;
    // Shear stress limit over k, and the strength of the hot-jet correction (0 turns it off).
    amrex::Real a1 = 0.31, hot = 1;

    AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
    void seed (amrex::Real* q) const noexcept {
        q[QK] = q[QEPS] = 0;
        if (!on) { return; }
        const amrex::Real s2 = q[QU]*q[QU] + q[QV]*q[QV] + q[QW]*q[QW];
        const amrex::Real k = amrex::Real(1.5) * intensity * intensity * s2;
        q[QK] = k0;
        q[QEPS] = c_mu * k0 * k0 / nut0;
        if (k > k0) {
            q[QK] = k;
            q[QEPS] = std::pow(c_mu, amrex::Real(0.75)) * k * std::sqrt(k) / length;
        }
    }
    // Factor on c_mu where the total temperature changes quickly (Abdol-Hamid et al. 2004). grad is |grad Tt| / Tt.
    AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
    amrex::Real heat (amrex::Real k, amrex::Real eps, amrex::Real grad, amrex::Real c2s) const noexcept {
        if (hot <= 0) { return 1; }
        const amrex::Real tg = grad * k * std::sqrt(k) / amrex::max(eps, eps_min);
        const amrex::Real mt2 = 2 * k / c2s;
        return amrex::min(1 + hot * tg * tg * tg / (amrex::Real(0.041) + amrex::max(mt2 - amrex::Real(0.01), amrex::Real(0))), amrex::Real(5));
    }
    // Eddy viscosity over density; the second bound limits the shear stress in fast strain.
    AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
    amrex::Real nut (amrex::Real k, amrex::Real eps, amrex::Real strain, amrex::Real ct) const noexcept {
        const amrex::Real n = ct * amrex::min(c_mu * k * k / amrex::max(eps, eps_min), amrex::Real(0.5477) * std::sqrt(k) * widest);
        const amrex::Real top = a1 * std::sqrt(ct) * k;
        return strain * n > top ? top / strain : n;
    }
    // Local change of k and eps over dt; gp is the squared rate that feeds production.
    AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
    void react (amrex::Real& k, amrex::Real& eps, amrex::Real gp, amrex::Real strain, amrex::Real ct,
                amrex::Real c2s, amrex::Real dt) const noexcept {
        const amrex::Real p = nut(k, eps, strain, ct) * gp;
        const amrex::Real w = eps / amrex::max(k, k_min);
        const amrex::Real kn = (k + dt * p) / (1 + dt * w * (1 + sarkar * 2 * k / c2s));
        const amrex::Real en = (eps + dt * c1 * w * p) / (1 + dt * c2 * w);
        k = amrex::max(kn, k_min);
        eps = amrex::max(en, std::pow(c_mu, amrex::Real(0.75)) * k * std::sqrt(k) / widest, eps_min);
    }
    // The same beside a wall: friction sets the production, and the distance y sets the size of the eddies.
    AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
    void react_wall (amrex::Real& k, amrex::Real& eps, amrex::Real production, amrex::Real y, amrex::Real dt) const noexcept {
        const amrex::Real f = std::pow(c_mu, amrex::Real(0.75)) / (amrex::Real(0.41) * y);
        k = amrex::max((k + dt * production) / (1 + dt * f * std::sqrt(k)), k_min);
        eps = amrex::max(f * k * std::sqrt(k), eps_min);
    }
};
