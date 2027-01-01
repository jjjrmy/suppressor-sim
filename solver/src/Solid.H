#pragma once
#include <AMReX_Algorithm.H>
#include <AMReX_Array.H>
#include <AMReX_GpuContainers.H>
#include <cmath>
#include <memory>
#include <string>
#include <vector>

template <class T>
amrex::Gpu::DeviceVector<T> to_device (std::vector<T> const& from)
{
    amrex::Gpu::DeviceVector<T> to(from.size());
    if (!from.empty()) { amrex::Gpu::copy(amrex::Gpu::hostToDevice, from.data(), from.data() + from.size(), to.data()); }
    return to;
}

// Static solids, queried as the solid z-intervals along a vertical line. SI units.
class Solid {
public:
    static constexpr int MAX_SPANS = 64;
    static constexpr int MAX_HITS = 128;
    static constexpr int MAX_MESHES = 4;

    struct Spans {
        int n = 0;
        amrex::Real z0[MAX_SPANS], z1[MAX_SPANS];
        // Which part each span belongs to: 0 for the first mesh, the barrel, and 1 for the rest.
        signed char part[MAX_SPANS], now = 1;
        AMREX_GPU_HOST_DEVICE AMREX_FORCE_INLINE
        bool add (amrex::Real a, amrex::Real b) noexcept {
            if (n == MAX_SPANS) { return false; }
            z0[n] = a; z1[n] = b; part[n] = now; ++n;
            return true;
        }
    };
    struct Mesh {
        float const* tris;
        int const* start;
        int const* items;
        amrex::Real x0, y0, x1, y1, h;
        int nx, ny;
    };
    // Plain data that device code can copy.
    struct View {
        amrex::GpuArray<Mesh, MAX_MESHES> mesh;
        amrex::GpuArray<amrex::Real, 4> const* sphere;
        amrex::GpuArray<amrex::Real, 4> const* tube;
        int nmesh, nsphere, ntube;

        // Solid spans along the line; bad gets a bit for each mesh the line enters without leaving, asked one per mesh it meets.
        AMREX_GPU_HOST_DEVICE inline
        void column (amrex::Real x, amrex::Real y, Spans& out, int& asked, int& bad) const noexcept;
    };

    void add_stl (std::string const& path, double scale);
    void add_sphere (double x, double y, double z, double r);
    // Solid where rin <= r < rout and z0 <= z < z1, around the z axis.
    void add_tube (double rin, double rout, double z0, double z1);
    bool empty () const { return m_meshes.empty() && m_spheres.empty() && m_tubes.empty(); }
    // Copies the shapes to the device; the view stays valid until the next call.
    View view ();
    void count (int mesh, amrex::Long asked, amrex::Long bad);
    // Throws when too many sample lines enter a mesh without leaving it; returns a note about the few that did.
    std::string check () const;

private:
    struct Store {
        std::string path;
        amrex::Gpu::DeviceVector<float> tris;
        amrex::Gpu::DeviceVector<int> start, items;
        Mesh mesh;
        amrex::Long asked = 0, bad = 0;
    };
    std::vector<std::unique_ptr<Store>> m_meshes;
    std::vector<amrex::GpuArray<amrex::Real, 4>> m_spheres, m_tubes;
    amrex::Gpu::DeviceVector<amrex::GpuArray<amrex::Real, 4>> m_sphere_data, m_tube_data;
};

namespace detail {
AMREX_GPU_HOST_DEVICE inline
bool cross_mesh (Solid::Mesh const& m, amrex::Real px, amrex::Real py, Solid::Spans& out) noexcept
{
    const int i = amrex::min(amrex::max(int((px - m.x0) / m.h), 0), m.nx - 1);
    const int j = amrex::min(amrex::max(int((py - m.y0) / m.h), 0), m.ny - 1);
    const int bin = j * m.nx + i;
    amrex::Real z[Solid::MAX_HITS];
    int sign[Solid::MAX_HITS];
    int n = 0;
    for (int q = m.start[bin]; q < m.start[bin + 1]; ++q) {
        float const* t = m.tris + 9 * std::size_t(m.items[q]);
        const amrex::Real ax = t[0] - px, ay = t[1] - py, bx = t[3] - px, by = t[4] - py, cx = t[6] - px, cy = t[7] - py;
        const amrex::Real wa = bx * cy - by * cx, wb = cx * ay - cy * ax, wc = ax * by - ay * bx;
        const amrex::Real area = wa + wb + wc;
        if (area == 0) { continue; }
        if (!((area > 0 && wa >= 0 && wb >= 0 && wc >= 0) || (area < 0 && wa <= 0 && wb <= 0 && wc <= 0))) { continue; }
        if (n == Solid::MAX_HITS) { return false; }
        // An upward-facing triangle is where a rising line leaves the solid.
        const amrex::Real hz = (wa * t[2] + wb * t[5] + wc * t[8]) / area;
        const int hs = area > 0 ? -1 : 1;
        int k = n++;
        for (; k > 0 && (z[k-1] > hz || (z[k-1] == hz && sign[k-1] > hs)); --k) { z[k] = z[k-1]; sign[k] = sign[k-1]; }
        z[k] = hz; sign[k] = hs;
    }
    int depth = 0, lowest = 0;
    amrex::Real z0 = 0;
    for (int k = 0; k < n; ++k) {
        const int next = depth + sign[k];
        if (depth <= 0 && next > 0) { z0 = z[k]; }
        if (depth > 0 && next <= 0 && !out.add(z0, z[k])) { return false; }
        depth = next;
        lowest = amrex::min(lowest, depth);
    }
    return depth == 0 && lowest == 0;
}
}

AMREX_GPU_HOST_DEVICE inline
void Solid::View::column (amrex::Real x, amrex::Real y, Spans& out, int& asked, int& bad) const noexcept
{
    out.n = 0;
    out.now = 1;
    asked = bad = 0;
    for (int s = 0; s < nsphere; ++s) {
        auto const& c = sphere[s];
        const amrex::Real d2 = c[3]*c[3] - (x-c[0])*(x-c[0]) - (y-c[1])*(y-c[1]);
        if (d2 > 0) { out.add(c[2] - std::sqrt(d2), c[2] + std::sqrt(d2)); }
    }
    const amrex::Real r = std::hypot(x, y);
    for (int t = 0; t < ntube; ++t) {
        if (r >= tube[t][0] && r < tube[t][1]) { out.add(tube[t][2], tube[t][3]); }
    }
    for (int k = 0; k < nmesh; ++k) {
        Mesh const& m = mesh[k];
        if (x < m.x0 || x > m.x1 || y < m.y0 || y > m.y1) { continue; }
        asked |= 1 << k;
        out.now = k == 0 ? 0 : 1;
        const int before = out.n;
        bool ok = false;
        // Round coordinates often hit vertices and edges, so lines are nudged, and nudged again if the count is off.
        // In single precision a nudge this small rounds away 31 mm from the axis, so it is 100 times larger there.
        const amrex::Real times = sizeof(amrex::Real) == 8 ? 1 : 100;
        for (int n = 1; n <= 4 && !ok; ++n) {
            out.n = before;
            ok = detail::cross_mesh(m, x + n * n * amrex::Real(1.37e-9) * times, y + n * n * amrex::Real(2.71e-9) * times, out);
        }
        if (!ok) { bad |= 1 << k; }
    }
}
