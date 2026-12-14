"""
NUADA sEMG kartı için 3D baskı kutu + üstte 2 x 9V pil yuvası (parametrik).

Çalıştırma:
    pip install manifold3d trimesh numpy matplotlib
    python nuada_kutu.py            # -> kutu_govde.stl, kutu_kapak.stl, onizleme.png

ÖNEMLİ: Aşağıdaki ölçüler fotoğraftan TAHMİN edilmiştir. Baskıdan önce
kumpasla ölçüp "ÖLÇ" yazan değerleri güncelleyin.

Eksenler (kartı fotoğraftaki gibi önünüzde tutarken):
    x = soldan sağa (kartın uzun kenarı)
    y = önden arkaya (arka = sensör modüllerinin / 3.5 mm jakların olduğu kenar)
    z = yukarı
Kart koordinatları kartın SOL-ÖN köşesinden ölçülür.
"""
from pathlib import Path

import numpy as np
import trimesh
from manifold3d import Manifold

# ----------------------------------------------------------------------------
# PARAMETRELER
# ----------------------------------------------------------------------------
# Pertinaks kart
PCB_W = 150.0        # ÖLÇ: kart genişliği (x)
PCB_D = 90.0         # ÖLÇ: kart derinliği (y)
PCB_T = 1.6          # kart kalınlığı

# Kartın dışına taşan parçalar
OH_BACK = 25.0       # ÖLÇ: sensör modüllerinin (jak ucu dahil) kartın arka kenarından taşması
OH_LEFT = 5.0        # ÖLÇ: ESP32 kartının sol kenardan taşması (taşmıyorsa 0)

# Yükseklikler
STANDOFF_H = 6.0     # kartın altındaki boşluk (lehim uçları + kablolar)
TOP_CLR = 26.0       # ÖLÇ: kart yüzeyinden en yüksek parçaya/kabloya kadar (+ pay)

# Kart montaj delikleri (köşelerde 3 mm delik varsa). Yoksa ayaklar yine
# destek olur, kartı çift taraflı bantla sabitleyin.
HOLE_INSET = 4.0     # ÖLÇ: delik merkezinin kart kenarlarından uzaklığı
PILOT_D = 2.5        # M3 vida için kılavuz deliği (PLA'ya kendinden kılavuzlu)

# 3.5 mm jak delikleri KAPAKTA: jakların girişi yukarı baktığı için her jakın
# tam üstünde bir delik var. Kapak kapalıyken jak görünür, fiş üstten takılır.
JACK_X = [19.0, 55.0, 89.0, 127.0]   # ÖLÇ: her jak girişinin merkezi, kartın sol kenarından
JACK_Y = 14.0        # ÖLÇ: jak girişinin merkezi, kartın ARKA kenarından dışarı doğru
JACK_HOLE_D = 10.0   # fiş gövdesi (~6-8 mm) rahat geçsin diye
JACK_CHAMFER = 1.0   # kapağın üst yüzünde fişi yönlendiren pah

# ESP32 USB-C erişimi: portlar kartın içine baktığı için kapakta pencere
USB_WIN = (52.0, 28.0, 26.0, 26.0)   # ÖLÇ: (x, y, genişlik, derinlik) kart koordinatında
                                     # L (90°) USB-C kablo önerilir

# MPU-6050 kutunun DIŞINDA, jumper kabloyla uzatılır. Kablo sağ duvardaki
# üstten açık kanaldan çıkar (4'lü Dupont başlığı sökmeden geçebilir).
MPU_EXIT_Y = 70.0    # kanal merkezinin kutunun ÖN dış yüzünden uzaklığı
MPU_EXIT_W = 12.0    # 4'lü Dupont başlığı ~10.2 x 2.5 mm
MPU_EXIT_DEPTH = 9.0 # kanalın üst kenardan derinliği

# Pil anahtarı (sağ duvar). İstemiyorsanız 0 yapın.
SWITCH_D = 6.2       # mini toggle anahtar için (2 kutuplu: +9V ve -9V hatları)

# Kutu
CLR = 1.5            # kart ile iç duvar arası boşluk
WALL = 2.4
FLOOR = 2.0
CORNER_R = 3.0
EAR_D = 10.0         # kapak vidaları için dış köşe kulakları
SCREW_PILOT = 2.6    # M3 kılavuz
SCREW_CLEAR = 3.4    # kapakta M3 geçiş
SCREW_HEAD_D = 6.2   # M3 vida başı havşası
LID_T = 2.4

# Pil yuvası (kapak üstünde, 9V piller yatık, yan yana)
BATT_L, BATT_W, BATT_H = 48.5, 26.5, 17.5   # standart 9V
BATT_N = 2
TRAY_CLR = 1.0
TRAY_WALL = 2.0
TRAY_WALL_H = 12.0
STRAP_W = 22.0       # cırt cırt (velcro) bant genişliği
STRAP_T = 3.0

SEG = 64

# ----------------------------------------------------------------------------
# Türetilmiş ölçüler
# ----------------------------------------------------------------------------
IN_X = OH_LEFT + PCB_W + 2 * CLR
IN_Y = PCB_D + OH_BACK + 2 * CLR
IN_Z = STANDOFF_H + PCB_T + TOP_CLR
OUT_X = IN_X + 2 * WALL
OUT_Y = IN_Y + 2 * WALL
OUT_Z = FLOOR + IN_Z

# Kartın sol-ön köşesinin kutu (dış) koordinatındaki yeri
BX = WALL + CLR + OH_LEFT
BY = WALL + CLR
BZ = FLOOR + STANDOFF_H          # kartın alt yüzü
BOARD_TOP = BZ + PCB_T


def box(x, y, z, sx, sy, sz):
    return Manifold.cube([sx, sy, sz]).translate([x, y, z])


def cyl(x, y, z, h, d, seg=SEG):
    return Manifold.cylinder(h, d / 2, d / 2, seg).translate([x, y, z])


def rounded_box(sx, sy, sz, r):
    cs = [cyl(px, py, 0, sz, 2 * r) for px in (r, sx - r) for py in (r, sy - r)]
    return Manifold.batch_hull(cs)


def ear_centers():
    o = EAR_D / 2 - 1.0  # kulak merkezi köşeden biraz dışarıda
    return [(-o + 1.5, -o + 1.5), (OUT_X + o - 1.5, -o + 1.5),
            (-o + 1.5, OUT_Y + o - 1.5), (OUT_X + o - 1.5, OUT_Y + o - 1.5)]


def outer_shell(height):
    s = rounded_box(OUT_X, OUT_Y, height, CORNER_R)
    for ex, ey in ear_centers():
        s += Manifold.batch_hull([cyl(ex, ey, 0, height, EAR_D),
                                  cyl(ex + (2 if ex < 0 else -2) * 2, ey + (2 if ey < 0 else -2) * 2,
                                      0, height, EAR_D)])
    return s


# ----------------------------------------------------------------------------
# GÖVDE
# ----------------------------------------------------------------------------
def make_body():
    body = outer_shell(OUT_Z)
    body -= box(WALL, WALL, FLOOR, IN_X, IN_Y, IN_Z + 1)

    # Kart ayakları (kart köşelerinin altında)
    for hx in (HOLE_INSET, PCB_W - HOLE_INSET):
        for hy in (HOLE_INSET, PCB_D - HOLE_INSET):
            x, y = BX + hx, BY + hy
            body += cyl(x, y, FLOOR - 0.01, STANDOFF_H + 0.01, 7.0)
            body -= cyl(x, y, FLOOR + 1.0, STANDOFF_H, PILOT_D)

    # MPU jumper kablosu çıkışı (sağ duvar, üstten açık U kanal)
    r = MPU_EXIT_W / 2
    mz = OUT_Z - MPU_EXIT_DEPTH + r
    exit_ = box(OUT_X - WALL - 1, MPU_EXIT_Y - r, mz, WALL + 2, MPU_EXIT_W, OUT_Z)
    exit_ += Manifold.cylinder(WALL + 2, r, r, SEG).rotate([0, 90, 0]) \
        .translate([OUT_X - WALL - 1, MPU_EXIT_Y, mz])
    body -= exit_

    # Pil anahtarı deliği (sağ duvar, önde)
    if SWITCH_D > 0:
        sz = BOARD_TOP + TOP_CLR * 0.55
        body -= Manifold.cylinder(WALL + 2, SWITCH_D / 2, SWITCH_D / 2, SEG) \
            .rotate([0, 90, 0]).translate([OUT_X - WALL - 1, BY + 15, sz])

    # Kapak vidası kılavuz delikleri
    for ex, ey in ear_centers():
        body -= cyl(ex, ey, OUT_Z - 14, 15, SCREW_PILOT)
    return body


# ----------------------------------------------------------------------------
# KAPAK (+ pil yuvası)
# ----------------------------------------------------------------------------
def tray_geometry():
    in_w = BATT_N * BATT_W + TRAY_CLR * 2          # x yönü
    in_l = BATT_L + TRAY_CLR * 2                    # y yönü
    tx = OUT_X - WALL - 6 - (in_w + 2 * TRAY_WALL)  # sağ tarafa yasla
    ty = WALL + 12.0                                # öne yasla (arkada jak delikleri var)
    return tx, ty, in_w, in_l


def jack_hole_centers():
    return [(BX + jx, BY + PCB_D + JACK_Y) for jx in JACK_X]


def make_lid():
    lid = outer_shell(LID_T)

    # Vida delikleri + havşa
    for ex, ey in ear_centers():
        lid -= cyl(ex, ey, -1, LID_T + 2, SCREW_CLEAR)
        lid -= Manifold.cylinder(1.6, SCREW_CLEAR / 2, SCREW_HEAD_D / 2, SEG) \
            .translate([ex, ey, LID_T - 1.6 + 0.01])

    # USB penceresi
    ux, uy, uw, ud = USB_WIN
    lid -= box(BX + ux, BY + uy, -1, uw, ud, LID_T + 2)

    # Jak delikleri (her jakın tam üstünde, üst yüzde pah)
    for jx, jy in jack_hole_centers():
        lid -= cyl(jx, jy, -1, LID_T + 2, JACK_HOLE_D)
        lid -= Manifold.cylinder(JACK_CHAMFER + 0.01, JACK_HOLE_D / 2,
                                 JACK_HOLE_D / 2 + JACK_CHAMFER, SEG) \
            .translate([jx, jy, LID_T - JACK_CHAMFER])

    # Pil yuvası: 3 duvar, ön tarafı (pil başlıkları için) açık
    tx, ty, in_w, in_l = tray_geometry()
    ow, ol = in_w + 2 * TRAY_WALL, in_l + TRAY_WALL
    tray = box(tx, ty, LID_T - 0.01, ow, ol, TRAY_WALL_H)
    tray -= box(tx + TRAY_WALL, ty - 1, LID_T - 0.5, in_w, in_l + 1, TRAY_WALL_H + 2)
    # Pillerin arasında alçak ayırıcı
    for i in range(1, BATT_N):
        tray += box(tx + TRAY_WALL + TRAY_CLR + i * BATT_W - 0.8, ty + 8, LID_T - 0.01,
                    1.6, in_l - 8, 5)
    lid += tray

    # Pil kablosu için kutuya giriş deliği (yuvanın açık ağzının önünde)
    lid -= cyl(tx + ow / 2, ty - 6, -1, LID_T + 2, 7.0)

    # Cırt cırt bant yarıkları: yuvanın sol ve sağ dışında, plakada
    sy = ty + ol / 2 - STRAP_W / 2
    for sx in (tx - STRAP_T - 1.0, tx + ow + 1.0):
        lid -= box(sx, sy, -1, STRAP_T, STRAP_W, LID_T + 2)
    return lid


# ----------------------------------------------------------------------------
def to_trimesh(m):
    mesh = m.to_mesh()
    return trimesh.Trimesh(vertices=np.asarray(mesh.vert_properties)[:, :3],
                           faces=np.asarray(mesh.tri_verts), process=True)


def preview(body, lid, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    from trimesh.remesh import subdivide_to_size

    def faces(m, color, light_dir):
        t = to_trimesh(m)
        v, f = subdivide_to_size(t.vertices, t.faces, max_edge=4.0)  # derinlik sıralaması için
        t = trimesh.Trimesh(v, f, process=False)
        light = np.clip(t.face_normals @ light_dir, 0, 1) * 0.6 + 0.4
        base = np.array(matplotlib.colors.to_rgb(color))
        return Poly3DCollection(t.vertices[t.faces], facecolors=base * light[:, None],
                                edgecolor="none")

    from matplotlib.patches import PathPatch
    from matplotlib.path import Path as MPath

    def elevation(ax, slab, title, mirror, color="#9db4c0"):
        """Duvar dilimini düzleme izdüşürüp 2D çizer (delikler net görünsün)."""
        verts, codes = [], []
        for c in slab.project().to_polygons():
            c = np.asarray(c)
            verts += list(c) + [c[0]]
            codes += [MPath.MOVETO] + [MPath.LINETO] * (len(c) - 1) + [MPath.CLOSEPOLY]
        ax.add_patch(PathPatch(MPath(verts, codes), facecolor=color, edgecolor="#40525c"))
        ax.autoscale_view(); ax.set_aspect("equal")
        if mirror:
            ax.invert_xaxis()
        ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{abs(v):.0f}"))
        ax.set_title(title); ax.set_xlabel("mm"); ax.grid(alpha=0.3)

    fig = plt.figure(figsize=(16, 11), dpi=100)
    ext = 30
    right = (body ^ box(OUT_X - WALL, -ext, -1, WALL + ext, OUT_Y + 2 * ext, OUT_Z + 2)) \
        .rotate([0, 90, 0]).rotate([0, 0, 90])       # (y, z) düzlemine
    ax = fig.add_subplot(2, 2, 1)
    elevation(ax, lid, "Kapak – üstten (4 jak deliği arkada, jakların tam üstünde)",
              mirror=False, color="#e0a458")
    ax.text(OUT_X / 2, -12, "ÖN", ha="center", va="top", fontsize=11, weight="bold")
    ax.text(OUT_X / 2, OUT_Y + 8, "ARKA (sensör modülleri)", ha="center", va="bottom",
            fontsize=11, weight="bold")
    ax.set_ylim(-22, OUT_Y + 20)
    elevation(fig.add_subplot(2, 2, 2), right,
              "Sağ duvar – dışarıdan bakış, ön solda (MPU kablo çıkışı + anahtar deliği)",
              mirror=True)

    views = [
        ("Gövde – genel görünüm", body, "#9db4c0", OUT_Z, (25, -40)),
        ("Kapak (pil yuvası, USB penceresi, bant yarıkları)", lid, "#e0a458",
         LID_T + TRAY_WALL_H, (45, -70)),
    ]
    for i, (title, m, color, top, (elev, azim)) in enumerate(views):
        ax = fig.add_subplot(2, 2, i + 3, projection="3d")
        az = np.radians(azim)
        light_dir = np.array([np.cos(az), np.sin(az), 0.8])
        ax.add_collection3d(faces(m, color, light_dir / np.linalg.norm(light_dir)))
        ax.set_xlim(-8, OUT_X + 8); ax.set_ylim(-8, OUT_Y + 8); ax.set_zlim(0, top)
        ax.set_box_aspect((OUT_X + 16, OUT_Y + 16, top))
        ax.view_init(elev=elev, azim=azim)
        ax.set_title(title); ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(path)


def main():
    out = Path(__file__).resolve().parent
    body, lid = make_body(), make_lid()
    for name, m in (("kutu_govde.stl", body), ("kutu_kapak.stl", lid)):
        t = to_trimesh(m)
        assert t.is_watertight, name
        t.export(out / name)
        ex = t.extents
        print(f"{name}: {ex[0]:.1f} x {ex[1]:.1f} x {ex[2]:.1f} mm, watertight={t.is_watertight}")
    print(f"İç hacim: {IN_X:.1f} x {IN_Y:.1f} x {IN_Z:.1f} mm")
    preview(body, lid, out / "onizleme.png")


if __name__ == "__main__":
    main()
