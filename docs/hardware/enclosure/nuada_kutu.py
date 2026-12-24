"""
NUADA sEMG kartı için 3D baskı kutu + üstte 2 x 9V pil yuvası (parametrik).

Çalıştırma:
    pip install manifold3d trimesh numpy matplotlib
    python nuada_kutu.py            # -> kutu_govde / kutu_kapak / kutu_powerbank.stl, onizleme.png

Ölçülerin kaynağı (17.12.2026):
    [K] = kumpasla ölçüldü
    [F] = fotoğraflardan hesaplandı (yaklaşık +-1.5 mm), baskıdan önce kontrol edin
    [T] = tahmin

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
PCB_W = 152.4        # [K] kart genişliği (x): 151.45 / 152.33 okundu, büyük olan + pay
PCB_D = 87.4         # [K] kart derinliği (y): 3.437 in = 87.3 mm
PCB_T = 1.6          # kart kalınlığı

# Kartın dışına taşan parçalar
OH_BACK = 0.0        # sensör modülleri kartın ÜSTÜNDE dik duruyor, arkaya taşmıyor
OH_LEFT = 10.0       # [T] ESP32 anteninin sol kenardan taşması (paylı)

# Yükseklikler
STANDOFF_H = 6.0     # kartın altındaki boşluk (lehim uçları + kablolar)
TOP_CLR = 29.0       # [K] modül tepesi kartın altından 29.5 mm (1.1625 in) -> üstünden 27.9 + pay

# Kart montaj delikleri (köşelerde 3 mm delik varsa). Yoksa ayaklar yine
# destek olur, kartı çift taraflı bantla sabitleyin.
HOLE_INSET = 4.0     # [T] delik merkezinin kart kenarlarından uzaklığı
PILOT_D = 2.5        # M3 vida için kılavuz deliği (PLA'ya kendinden kılavuzlu)

# 3.5 mm jak delikleri KAPAKTA: jakların girişi yukarı baktığı için her jakın
# tam üstünde bir delik var. Kapak kapalıyken jak görünür, fiş üstten takılır.
# Jaklar arası mesafe [K]: 30.5 / 29.3 / 31.2 mm. Kart kenarına göre konum [F].
# (x, y): jak ağzının merkezi, kartın SOL-ÖN köşesinden
JACKS = [(26.9, 75.3), (57.4, 74.5), (86.7, 73.8), (117.9, 73.3)]
JACK_HOLE_D = 12.0   # fiş gövdesi + konum toleransı
JACK_HOLE_EXTRA = 3.0  # deliği x yönünde uzatır (x konumu daha belirsiz); 0 = yuvarlak
JACK_SLOT_W = 10.0   # L fişin kablo kolu için delikten arka kenara kanal (0 = yok);
                     # kol kanala gömülür, fiş jaka sonuna kadar girer
JACK_CHAMFER = 1.0   # kapağın üst yüzünde fişi yönlendiren pah

# ESP32 USB-C erişimi: portlar kartın içine baktığı için kapakta pencere
USB_WIN = (58.0, 20.0, 32.0, 30.0)   # [F] (x, y, genişlik, derinlik) kart koordinatında;
                                     # port ağzı x~64, MPU soketi x~85 -> fiş düz takılabilir

# MPU-6050 kutunun DIŞINDA, jumper kabloyla uzatılır. Kablo sağ duvardaki
# üstten açık kanaldan çıkar (4'lü Dupont başlığı sökmeden geçebilir).
MPU_EXIT_Y = 64.0    # kanal merkezinin kutunun ÖN dış yüzünden uzaklığı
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

WIRE_HOLE_D = 9.0    # 4 pil teli birlikte
WIRE_MOUTH_W = 4.0   # kenardaki ağız (tel ~2 mm)

# Powerbank bölmesi (gövdenin ALTINA vidalanan ayrı parça, sağ kenarı açık)
PB_L, PB_W, PB_H = 146.0, 68.0, 16.0   # powerbank: uzunluk (x), genişlik (y), kalınlık
PB_CLR_W = 1.6       # genişlikte toplam boşluk
PB_CLR_H = 1.5       # kalınlıkta toplam boşluk
PB_LIP_H = 0.8       # ağızdaki eşik, powerbank kendiliğinden kaymasın diye (0 = yok)
PB_LIP_W = 2.0
PB_FLOOR = 2.4
PB_GRIP_D = 30.0     # ağızda parmakla tutma girintisi (çapı)
PB_GRIP_DEPTH = 6.0  # girintinin içeri derinliği
# Juo JLP210: EKRAN AŞAĞI, USB portları SAĞA (açık kenara) bakar; düğme ARKAYA gelir.
# Konumlar ürün görselinden oranlandı [T]; powerbank elinizdeyken ölçüp düzeltin.
PB_SCREEN_X = 28.5   # [T] ekran merkezi, portların olduğu kısa kenardan
PB_SCREEN_D = 40.0   # pencere çapı (ekran ~36 mm)
PB_BTN_X = 22.0      # [T] düğme merkezi, portların olduğu kısa kenardan
PB_BTN_L = 24.0      # delik uzunluğu (düğme ~14 mm + tolerans)
PB_BTN_H = 8.0       # delik yüksekliği
PB_PUSH_W = 0.0      # sol duvarda itme açıklığı genişliği (0 = kapalı)
PB_SCREW_SEAT = 4.0  # vida başının altında kalan malzeme (M3x12)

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
        body -= cyl(ex, ey, -1, 11, SCREW_PILOT)       # alttan powerbank bölmesi için
    return body


# ----------------------------------------------------------------------------
# KAPAK (+ pil yuvası)
# ----------------------------------------------------------------------------
def tray_geometry():
    in_w = BATT_N * BATT_W + TRAY_CLR * 2          # x yönü
    in_l = BATT_L + TRAY_CLR * 2                    # y yönü
    tx = OUT_X - WALL - 2 - (in_w + 2 * TRAY_WALL)  # sağ tarafa yasla
    ty = WALL + 12.0                                # öne yasla (arkada jak delikleri var)
    return tx, ty, in_w, in_l


def jack_hole_centers():
    return [(BX + jx, BY + jy) for jx, jy in JACKS]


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
        ends = (jx - JACK_HOLE_EXTRA / 2, jx + JACK_HOLE_EXTRA / 2)
        lid -= Manifold.batch_hull([cyl(x, jy, -1, LID_T + 2, JACK_HOLE_D) for x in ends])
        lid -= Manifold.batch_hull([
            Manifold.cylinder(JACK_CHAMFER + 0.01, JACK_HOLE_D / 2,
                              JACK_HOLE_D / 2 + JACK_CHAMFER, SEG)
            .translate([x, jy, LID_T - JACK_CHAMFER]) for x in ends])

        if JACK_SLOT_W > 0:
            lid -= box(jx - JACK_SLOT_W / 2, jy, -1, JACK_SLOT_W, OUT_Y, LID_T + 2)

    # Pil yuvası: 3 duvar, ön tarafı (pil başlıkları için) açık
    tx, ty, in_w, in_l = tray_geometry()
    ow, ol = in_w + 2 * TRAY_WALL, in_l + TRAY_WALL
    tray = box(tx, ty, LID_T - 0.01, ow, ol, TRAY_WALL_H)
    tray -= box(tx + TRAY_WALL, ty - 1, LID_T - 0.5, in_w, in_l + 1, TRAY_WALL_H + 2)
    lid += tray

    # Pil kablosu girişi: ön kenara açık. Başlıklar kabloya lehimli olduğu için
    # teller dar ağızdan tek tek yandan sokulur, geniş delikte toplanır.
    wx, wy = tx + ow / 2, ty - 6
    lid -= cyl(wx, wy, -1, LID_T + 2, WIRE_HOLE_D)
    lid -= box(wx - WIRE_MOUTH_W / 2, -1, -1, WIRE_MOUTH_W, wy + 1, LID_T + 2)

    # Cırt cırt bant: yuvanın iki yan duvarında, taban hizasında. Bant pillerin
    # altından geçip üstte kapanır; kapağı sökmeden takılır.
    lid -= box(tx - 1, ty + ol / 2 - STRAP_W / 2, LID_T, ow + 2, STRAP_W, STRAP_T)
    return lid


# ----------------------------------------------------------------------------
# POWERBANK BÖLMESİ (üstünü gövdenin tabanı kapatır)
# ----------------------------------------------------------------------------
PB_Z = PB_FLOOR + PB_H + PB_CLR_H                    # parçanın toplam yüksekliği
PB_X0 = OUT_X - (PB_L + 1.0 + PB_LIP_W)              # dayama yüzü
PB_PORT_X = PB_X0 + 0.5 + PB_L                      # powerbankin port kenarı
PB_Y0 = (OUT_Y - (PB_W + PB_CLR_W)) / 2


def make_powerbank():
    w = PB_W + PB_CLR_W
    h = PB_Z - PB_FLOOR + 1
    m = outer_shell(PB_Z)
    m -= box(WALL, WALL, PB_FLOOR, IN_X, IN_Y, h)
    # Powerbanki yönlendiren iki ray + solda dayama duvarı
    m += box(PB_X0 - WALL, PB_Y0 - WALL, PB_FLOOR - 0.01,
             OUT_X - PB_X0, w + 2 * WALL, h - 1 + 0.01)
    m -= box(PB_X0, PB_Y0, PB_FLOOR, PB_L + 50, w, h)
    # Sol duvar ve dayamadaki itme açıklığı
    if PB_PUSH_W > 0:
        m -= box(-1, OUT_Y / 2 - PB_PUSH_W / 2, PB_FLOOR, PB_X0 + 2, PB_PUSH_W, h)
    # Ağızdaki alçak eşik (iki yanı eğimli)
    if PB_LIP_H > 0:
        m += Manifold.batch_hull([
            box(OUT_X - PB_LIP_W, PB_Y0, PB_FLOOR - 0.5, PB_LIP_W, w, 0.5),
            box(OUT_X - PB_LIP_W * 0.6, PB_Y0, PB_FLOOR - 0.5, PB_LIP_W * 0.2, w,
                0.5 + PB_LIP_H)])
    # Parmak girintisi
    m -= cyl(OUT_X + PB_GRIP_D / 2 - PB_GRIP_DEPTH, OUT_Y / 2, -1, PB_FLOOR + 3, PB_GRIP_D)
    # Tabanda şarj ekranı penceresi (dış yüzde pah)
    sx = PB_PORT_X - PB_SCREEN_X
    m -= cyl(sx, OUT_Y / 2, -1, PB_FLOOR + 2, PB_SCREEN_D)
    m -= Manifold.cylinder(1.01, PB_SCREEN_D / 2 + 1, PB_SCREEN_D / 2, SEG) \
        .translate([sx, OUT_Y / 2, -0.01])
    # Arkada düğme deliği: ray ile dış duvar arası doldurulur ki çubuk boşluğa kaçmasın
    bx, bz, yr = PB_PORT_X - PB_BTN_X, PB_FLOOR + PB_H / 2, PB_Y0 + w
    m += box(bx - PB_BTN_L / 2 - 3, yr, PB_FLOOR - 0.01, PB_BTN_L + 6, OUT_Y - yr - 0.5,
             PB_Z - PB_FLOOR + 0.01)
    r = PB_BTN_H / 2
    m -= Manifold.batch_hull([
        Manifold.cylinder(OUT_Y - yr + 2, r, r, SEG).rotate([-90, 0, 0])
        .translate([x, yr - 1, bz]) for x in (bx - PB_BTN_L / 2 + r, bx + PB_BTN_L / 2 - r)])
    # Alttan vida delikleri (baş, kulağın içine gömülür)
    for ex, ey in ear_centers():
        m -= cyl(ex, ey, -1, PB_Z + 2, SCREW_CLEAR)
        m -= cyl(ex, ey, -1, PB_Z - PB_SCREW_SEAT + 1, SCREW_HEAD_D)
    return m


# ----------------------------------------------------------------------------
def to_trimesh(m):
    mesh = m.to_mesh()
    return trimesh.Trimesh(vertices=np.asarray(mesh.vert_properties)[:, :3],
                           faces=np.asarray(mesh.tri_verts), process=True)


def preview(body, lid, pb, path):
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

    fig = plt.figure(figsize=(22, 11), dpi=100)
    ext = 30
    right = ((body + pb.translate([0, 0, -PB_Z])) ^ box(OUT_X - WALL, -ext, -PB_Z - 1, WALL + ext,
                                                        OUT_Y + 2 * ext, OUT_Z + PB_Z + 2)) \
        .rotate([0, 90, 0]).rotate([0, 0, 90])       # (y, z) düzlemine
    ax = fig.add_subplot(2, 3, 1)
    elevation(ax, lid, "Kapak – üstten (4 jak deliği arkada, jakların tam üstünde)",
              mirror=False, color="#e0a458")
    ax.text(OUT_X / 2, -12, "ÖN", ha="center", va="top", fontsize=11, weight="bold")
    ax.text(OUT_X / 2, OUT_Y + 8, "ARKA (sensör modülleri)", ha="center", va="bottom",
            fontsize=11, weight="bold")
    ax.set_ylim(-22, OUT_Y + 20)
    ax = fig.add_subplot(2, 3, 2)
    elevation(ax, right, "Sağ taraf – gövde + altta powerbank bölmesi (ön solda)", mirror=True)
    ax.add_patch(plt.Rectangle((-(OUT_Y + PB_W) / 2, -PB_Z + PB_FLOOR), PB_W, PB_H,
                               fill=False, ls="--", ec="crimson"))
    ax.text(-OUT_Y / 2, -PB_Z + PB_FLOOR + PB_H / 2, "powerbank", color="crimson",
            ha="center", va="center")

    ax = fig.add_subplot(4, 3, 3)
    elevation(ax, pb, "Powerbank bölmesi – ALTTAN bakış (ekran penceresi)", mirror=True,
              color="#8fb58a")
    ax.add_patch(plt.Rectangle((PB_PORT_X - PB_L, (OUT_Y - PB_W) / 2), PB_L, PB_W,
                               fill=False, ls="--", ec="crimson"))
    ax = fig.add_subplot(4, 3, 6)
    back = (pb ^ box(-ext, PB_Y0 + PB_W + PB_CLR_W, -1, OUT_X + 2 * ext, 60, PB_Z + 2)) \
        .rotate([-90, 0, 0])
    elevation(ax, back, "Powerbank bölmesi – ARKADAN bakış (düğme deliği)", mirror=True,
              color="#8fb58a")

    views = [
        ("Gövde – genel görünüm", body, "#9db4c0", OUT_Z, (25, -40)),
        ("Kapak (pil yuvası, USB penceresi, bant yarıkları)", lid, "#e0a458",
         LID_T + TRAY_WALL_H, (45, -70)),
        ("Powerbank bölmesi (sağ kenar açık)", pb, "#8fb58a", PB_Z, (40, -50)),
    ]
    for i, (title, m, color, top, (elev, azim)) in enumerate(views):
        ax = fig.add_subplot(2, 3, i + 4, projection="3d")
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
    body, lid, pb = make_body(), make_lid(), make_powerbank()
    for name, m in (("kutu_govde.stl", body), ("kutu_kapak.stl", lid),
                    ("kutu_powerbank.stl", pb)):
        t = to_trimesh(m)
        assert t.is_watertight, name
        t.export(out / name)
        ex = t.extents
        print(f"{name}: {ex[0]:.1f} x {ex[1]:.1f} x {ex[2]:.1f} mm, watertight={t.is_watertight}")
    print(f"İç hacim: {IN_X:.1f} x {IN_Y:.1f} x {IN_Z:.1f} mm")
    preview(body, lid, pb, out / "onizleme.png")


if __name__ == "__main__":
    main()
