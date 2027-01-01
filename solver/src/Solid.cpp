#include "Solid.H"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <limits>
#include <sstream>
#include <stdexcept>

// Whether a triangle has no area seen from above, so no line along z can cross it.
// Told from the corners alone: once a line's position is subtracted, a combined multiply-add leaves noise instead of 0.
static bool upright (std::array<float, 9> const& t, double bin)
{
    const double ux = double(t[3]) - t[0], uy = double(t[4]) - t[1], vx = double(t[6]) - t[0], vy = double(t[7]) - t[1];
    // Two products compared, because their difference could become a multiply-add too.
    const double a = ux * vy, b = uy * vx;
    // One this small has an area, but a line across its bin can't tell it from rounding.
    const double least = 16 * double(std::numeric_limits<amrex::Real>::epsilon()) * bin;
    return a == b || std::max({std::abs(ux), std::abs(uy), std::abs(vx), std::abs(vy)}) < least;
}

void Solid::add_sphere (double x, double y, double z, double r) { m_spheres.push_back({amrex::Real(x), amrex::Real(y), amrex::Real(z), amrex::Real(r)}); }
void Solid::add_tube (double rin, double rout, double z0, double z1) { m_tubes.push_back({amrex::Real(rin), amrex::Real(rout), amrex::Real(z0), amrex::Real(z1)}); }

void Solid::add_stl (std::string const& path, double scale)
{
    std::ifstream f(path, std::ios::binary);
    if (!f) { throw std::runtime_error("cannot open " + path); }
    std::string data((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    if (int(m_meshes.size()) == MAX_MESHES) { throw std::runtime_error("too many STL files"); }
    auto store = std::make_unique<Store>();
    store->path = path;
    Mesh& m = store->mesh;
    std::vector<std::array<float, 9>> tris;
    std::uint32_t n = 0;
    if (data.size() >= 84) { std::memcpy(&n, data.data() + 80, 4); }
    if (data.size() == 84 + std::size_t(n) * 50) {
        tris.resize(n);
        for (std::uint32_t t = 0; t < n; ++t) {
            std::memcpy(tris[t].data(), data.data() + 84 + std::size_t(t) * 50 + 12, 36);
        }
    } else {
        std::istringstream in(data);
        std::string w;
        std::vector<float> v;
        while (in >> w) {
            if (w == "vertex") { float a, b, c; in >> a >> b >> c; v.insert(v.end(), {a, b, c}); }
        }
        for (std::size_t i = 0; i + 9 <= v.size(); i += 9) {
            std::array<float, 9> t;
            std::copy_n(v.begin() + long(i), 9, t.begin());
            tris.push_back(t);
        }
    }
    if (tris.empty()) { throw std::runtime_error("no triangles in " + path); }

    m.x0 = m.y0 = 1e30; m.x1 = m.y1 = -1e30;
    for (auto& t : tris) {
        for (auto& c : t) {
            if (!std::isfinite(c)) { throw std::runtime_error(path + ": a vertex is not a finite number"); }
            c = float(c * scale);
        }
        for (int k = 0; k < 9; k += 3) {
            m.x0 = std::min(m.x0, amrex::Real(t[k])); m.x1 = std::max(m.x1, amrex::Real(t[k]));
            m.y0 = std::min(m.y0, amrex::Real(t[k+1])); m.y1 = std::max(m.y1, amrex::Real(t[k+1]));
        }
    }
    m.h = std::max(m.x1 - m.x0, m.y1 - m.y0) / 128 + amrex::Real(1e-12);
    m.nx = int((m.x1 - m.x0) / m.h) + 1;
    m.ny = int((m.y1 - m.y0) / m.h) + 1;
    std::vector<std::vector<int>> bins(std::size_t(m.nx) * m.ny);
    for (int t = 0; t < int(tris.size()); ++t) {
        auto const& a = tris[t];
        if (upright(a, m.h)) { continue; }
        const int i0 = int((std::min({a[0], a[3], a[6]}) - m.x0) / m.h);
        const int i1 = int((std::max({a[0], a[3], a[6]}) - m.x0) / m.h);
        const int j0 = int((std::min({a[1], a[4], a[7]}) - m.y0) / m.h);
        const int j1 = int((std::max({a[1], a[4], a[7]}) - m.y0) / m.h);
        for (int j = std::max(j0, 0); j <= std::min(j1, m.ny - 1); ++j) {
            for (int i = std::max(i0, 0); i <= std::min(i1, m.nx - 1); ++i) { bins[std::size_t(j) * m.nx + i].push_back(t); }
        }
    }
    std::vector<int> start{0}, items;
    for (auto const& b : bins) {
        items.insert(items.end(), b.begin(), b.end());
        start.push_back(int(items.size()));
    }
    std::vector<float> flat;
    flat.reserve(tris.size() * 9);
    for (auto const& t : tris) { flat.insert(flat.end(), t.begin(), t.end()); }
    store->tris = to_device(flat);
    store->start = to_device(start);
    store->items = to_device(items);
    m.tris = store->tris.data();
    m.start = store->start.data();
    m.items = store->items.data();
    m_meshes.push_back(std::move(store));
}

Solid::View Solid::view ()
{
    m_sphere_data = to_device(m_spheres);
    m_tube_data = to_device(m_tubes);
    View v{};
    v.nmesh = int(m_meshes.size());
    for (int k = 0; k < v.nmesh; ++k) { v.mesh[k] = m_meshes[k]->mesh; }
    v.sphere = m_sphere_data.data();
    v.nsphere = int(m_spheres.size());
    v.tube = m_tube_data.data();
    v.ntube = int(m_tubes.size());
    return v;
}

void Solid::count (int mesh, amrex::Long asked, amrex::Long bad)
{
    m_meshes[mesh]->asked += asked;
    m_meshes[mesh]->bad += bad;
}

std::string Solid::check () const
{
    std::string note;
    for (auto const& m : m_meshes) {
        if (!m->bad) { continue; }
        const std::string what = m->path + ": " + std::to_string(m->bad) + " of " + std::to_string(m->asked)
            + " sample lines enter the mesh without leaving it (holes, inward-facing triangles or over " + std::to_string(MAX_SPANS) + " walls in a row)";
        if (double(m->bad) > 1e-3 * double(m->asked)) { throw std::runtime_error(what + "; repair the STL first"); }
        note += "warning: " + what + "\n";
    }
    return note;
}
