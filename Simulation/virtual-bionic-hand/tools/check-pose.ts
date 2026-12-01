// Dev check: fingertip distances per gesture (headless, no rendering).
// "pad gap" = surface gap between the thumb and index/middle fingertip pads (negative = overlap).
import { Matrix4, Mesh, Vector3 } from 'three';
import { VirtualHand } from '../src/hand/VirtualHand';
import { GESTURE_PROFILES } from '../src/hand/GestureController';
import { FINGER_IDS, GESTURE_IDS, type FingerValues } from '../src/types/telemetry';

export const hand = new VirtualHand();
const mesh = (name: string): Mesh => {
  const n = hand.root.getObjectByName(name);
  if (!n) throw new Error(name);
  return n as Mesh;
};
const tipOf = (name: string, extra: number): Vector3 => new Vector3(0, extra, 0).applyMatrix4(mesh(name).matrixWorld);
const verts = (m: Mesh): Vector3[] => {
  const p = m.geometry.attributes.position;
  const out: Vector3[] = [];
  for (let i = 0; i < p.count; i++) out.push(new Vector3(p.getX(i), p.getY(i), p.getZ(i)).applyMatrix4(m.matrixWorld));
  return out;
};

/** Surface gap between two ellipsoidal pads; negative = interpenetration depth (approx.). */
export function padGap(aName: string, bName: string): number {
  hand.root.updateMatrixWorld(true);
  const a = mesh(aName), b = mesh(bName);
  const av = verts(a), bv = verts(b);
  let pen = 0;
  for (const [pts, other] of [[av, b], [bv, a]] as const) {
    const inv = new Matrix4().copy(other.matrixWorld).invert();
    const r = Math.min(other.scale.x, other.scale.y, other.scale.z);
    for (const v of pts) {
      const l = v.clone().applyMatrix4(inv).length();
      if (l < 1) pen = Math.max(pen, (1 - l) * r);
    }
  }
  if (pen > 0) return -pen;
  let d = Infinity;
  for (const p of av) for (const q of bv) d = Math.min(d, p.distanceToSquared(q));
  return Math.sqrt(d);
}

export function setPose(pose: FingerValues, opposition = 0): void {
  for (const f of FINGER_IDS) hand.fingers[f].snapTo(pose[f], f === 'thumb' ? opposition : 0);
  hand.root.updateMatrixWorld(true);
}

if (process.argv[1]?.includes('check-pose')) {
  for (const g of GESTURE_IDS) {
    const prof = GESTURE_PROFILES[g];
    setPose(prof.pose, prof.thumbOpposition ?? 0);
    const t = tipOf('ThumbTip', 0.38 + 0.1);
    const i = tipOf('IndexTip', 0.1);
    const m = tipOf('MiddleTip', 0.1);
    console.log(g.padEnd(22), 'thumb-index', t.distanceTo(i).toFixed(2), 'thumb-middle', t.distanceTo(m).toFixed(2),
      'pad gap T-I', padGap('ThumbTip_Pad', 'IndexDIP_Pad').toFixed(3), 'T-M', padGap('ThumbTip_Pad', 'MiddleDIP_Pad').toFixed(3),
      'idx z', i.z.toFixed(2), 'idx y', i.y.toFixed(2));
  }
}
