import { useEffect, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import type { Frame, Site } from "./api";

const COLOR = { green: 0x0aac23, yellow: 0xfbb315, red: 0xdc3c3d, out: 0xdc3c3d } as const;
const GAP = 3.4;
// Picture quality steps, best first. A device that struggles moves down a step, so the rest of the page stays quick.
const QUALITY = [{ sharp: 2, shadows: true, fps: 60 }, { sharp: 1, shadows: false, fps: 30 }, { sharp: 1, shadows: false, fps: 10 }] as const;
/** No graphics card: the processor has to draw everything. */
function drawnByProcessor(gl: WebGLRenderingContext | WebGL2RenderingContext): boolean {
  const info = gl.getExtension("WEBGL_debug_renderer_info");
  return !!info && /swiftshader|llvmpipe|software|basic render/i.test(String(gl.getParameter(info.UNMASKED_RENDERER_WEBGL)));
}

function sign(text: string): THREE.Sprite {
  const c = document.createElement("canvas");
  c.width = 512; c.height = 128;
  const g = c.getContext("2d")!;
  g.fillStyle = "#fff"; g.beginPath(); g.roundRect(6, 14, 500, 100, 22); g.fill();
  g.fillStyle = "#171a20"; g.font = "700 58px 'Montserrat Variable', sans-serif"; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(text, 256, 67);
  const map = new THREE.CanvasTexture(c);
  map.colorSpace = THREE.SRGBColorSpace;
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map, depthTest: false }));
  s.scale.set(3.1, 0.78, 1);
  return s;
}

/** The same live numbers as the flat floor, in 3D. Tap a tower to open that part. */
export default function Scene3D({ site, frame, pick }: { site: Site; frame: Frame; pick: (part: string) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const now = useRef(frame);
  now.current = frame;
  const onPick = useRef(pick);
  onPick.current = pick;

  useEffect(() => {
    const el = box.current!;
    let renderer: THREE.WebGLRenderer;
    try { renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true }); } catch { el.textContent = "3D does not work on this device. The flat floor shows the same things."; return; }
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const n = site.stations.length, wide = (n - 1) * GAP, x = (i: number) => i * GAP - wide / 2;
    const scene = new THREE.Scene();
    const cam = new THREE.PerspectiveCamera(22, 1, 1, 400);
    let step = drawnByProcessor(renderer.getContext()) ? 2 : 0;
    const setQuality = () => {
      renderer.setPixelRatio(Math.min(QUALITY[step]!.sharp, devicePixelRatio));
      renderer.shadowMap.enabled = QUALITY[step]!.shadows;
      scene.traverse((o) => { const m = (o as THREE.Mesh).material as THREE.Material | undefined; if (m) m.needsUpdate = true; });
      el.dataset.quality = String(step);
    };
    setQuality();
    el.append(renderer.domElement);
    renderer.domElement.setAttribute("aria-label", "3D factory floor"); renderer.domElement.setAttribute("role", "img");
    scene.add(new THREE.HemisphereLight(0xffffff, 0x55585f, 2.3));
    const sun = new THREE.DirectionalLight(0xffffff, 2.6);
    sun.position.set(-8, 16, 10); sun.castShadow = true; sun.shadow.mapSize.set(1024, 1024);
    Object.assign(sun.shadow.camera, { left: -wide, right: wide, top: 14, bottom: -14 });
    scene.add(sun);
    const mat = (color: number) => new THREE.MeshStandardMaterial({ color, roughness: 0.75 });
    const add = (g: THREE.BufferGeometry, color: number, px: number, py: number, pz: number, parent: THREE.Object3D = scene) => {
      const m = new THREE.Mesh(g, mat(color)); m.position.set(px, py, pz); m.castShadow = m.receiveShadow = true; parent.add(m); return m;
    };
    add(new THREE.BoxGeometry(wide + 11, 0.3, 11), 0x2b2d33, -1.6, -0.15, 0.6);
    add(new THREE.BoxGeometry(wide + 4, 0.5, 1.5), 0x6b6e76, 0, 0.25, -2.2);
    add(new THREE.BoxGeometry(wide + 9, 0.06, 1.6), 0x44474e, -1.6, 0.04, 4);
    add(new THREE.BoxGeometry(3, 2.4, 3), 0xe8e9eb, x(0) - 4.6, 1.2, 1.4);
    add(new THREE.BoxGeometry(3.4, 0.35, 3.4), 0x171a20, x(0) - 4.6, 2.55, 1.4);
    const store = sign("Storeroom"); store.position.set(x(0) - 4.6, 3.5, 1.4); scene.add(store);
    const units = Array.from({ length: Math.ceil(n * 0.8) }, () => { // white battery boxes with a dark vent and a small light
      const u = add(new THREE.BoxGeometry(1.5, 0.95, 0.85), 0xfafafa, 0, 0.98, -2.2);
      add(new THREE.BoxGeometry(0.5, 0.6, 0.03), 0x393c41, -0.38, 0, 0.43, u); add(new THREE.BoxGeometry(0.5, 0.05, 0.03), COLOR.green, 0.36, 0.25, 0.43, u);
      return u;
    });
    const towers = new Map<string, { glass: THREE.Mesh; fill: THREE.Mesh }>();
    site.stations.forEach((s, i) => {
      add(new THREE.BoxGeometry(2.8, 0.16, 2.9), 0x3d4047, x(i), 0.08, 0.6);
      const label = sign(s.name); label.position.set(x(i), 3.4, 0.5); scene.add(label);
      const parts = site.parts.filter((p) => p.station === s.id);
      parts.forEach((p, k) => {
        const px = x(i) + (k - (parts.length - 1) / 2) * (parts.length > 2 ? 0.85 : 1.2), r = parts.length > 2 ? 0.36 : 0.48;
        const glass = add(new THREE.CylinderGeometry(r + 0.05, r + 0.05, 2.3, 24, 1, true), 0xdfe3ea, px, 1.3, 0.6);
        Object.assign(glass.material, { transparent: true, opacity: 0.22, side: THREE.DoubleSide }); glass.castShadow = false;
        const fill = add(new THREE.CylinderGeometry(r, r, 1, 24), COLOR.green, px, 0.6, 0.6);
        glass.userData.part = fill.userData.part = p.id;
        towers.set(p.id, { glass, fill });
      });
    });
    const carts = Array.from({ length: site.carts }, (_, i) => {
      const g = new THREE.Group();
      add(new THREE.BoxGeometry(1.5, 0.35, 0.9), 0xf1f2f3, 0, 0.42, 0, g); add(new THREE.BoxGeometry(0.4, 0.9, 0.8), 0x171a20, 0.6, 0.9, 0, g);
      const load = add(new THREE.BoxGeometry(0.75, 0.6, 0.75), 0xc9a476, -0.25, 0.9, 0, g);
      const lamp = add(new THREE.SphereGeometry(0.16, 16, 12), COLOR.green, 0.6, 1.5, 0, g);
      for (const a of [-0.5, 0.5]) for (const b of [-0.42, 0.42]) add(new THREE.SphereGeometry(0.19, 12, 10), 0x0d0e11, a, 0.2, b, g);
      g.position.set(x(0) - 4.6 + i * 1.8, 0, 4); scene.add(g);
      return { g, load, lamp };
    });
    const controls = new OrbitControls(cam, renderer.domElement);
    Object.assign(controls, { enablePan: false, minPolarAngle: 0.35, maxPolarAngle: 1.35, minAzimuthAngle: -0.8, maxAzimuthAngle: 0.8, enableDamping: true });
    renderer.domElement.style.touchAction = "pan-y"; // swiping up and down still scrolls the page
    const order = new Map(site.stations.map((s, i) => [s.id, i]));
    const trouble = now.current.risks.find((r) => r.level === "out" || r.level === "red");
    const look = new THREE.Vector3(-1.5, 0.9, 0.7);
    let narrow = false;
    const fit = () => {
      const w = el.clientWidth, h = el.clientHeight;
      renderer.setSize(w, h); cam.aspect = w / h; cam.updateProjectionMatrix();
      const half = Math.tan((cam.fov * Math.PI) / 360), was = narrow;
      narrow = cam.aspect < 1.9; // phones: come closer, show a few stations, swipe sideways for the rest
      if (narrow && !was) look.x = trouble ? x(order.get(trouble.station)!) : x(0) + 1.5;
      if (!narrow) look.x = -1.5;
      const d = narrow ? 14 / 2 / half / cam.aspect : Math.max(5.2 / half, (wide + 9.5) / 2 / half / cam.aspect + 4);
      Object.assign(controls, { enableRotate: !narrow, enablePan: narrow, screenSpacePanning: false });
      controls.touches.ONE = narrow ? THREE.TOUCH.PAN : THREE.TOUCH.ROTATE; controls.mouseButtons.LEFT = narrow ? THREE.MOUSE.PAN : THREE.MOUSE.ROTATE;
      controls.target.copy(look); cam.position.set(look.x, look.y + d * 0.5, look.z + d * 0.866); controls.minDistance = d * 0.4; controls.maxDistance = d * 1.3; controls.update();
    };
    const eyes = new ResizeObserver(fit); eyes.observe(el); fit();
    const ray = new THREE.Raycaster(), at = new THREE.Vector2(); let from = [0, 0];
    const down = (e: PointerEvent) => { from = [e.clientX, e.clientY]; };
    const up = (e: PointerEvent) => {
      if (Math.hypot(e.clientX - from[0]!, e.clientY - from[1]!) > 6) return;
      const b = renderer.domElement.getBoundingClientRect();
      at.set(((e.clientX - b.left) / b.width) * 2 - 1, -((e.clientY - b.top) / b.height) * 2 + 1);
      ray.setFromCamera(at, cam);
      const hit = ray.intersectObjects([...towers.values()].flatMap((t) => [t.glass, t.fill]))[0];
      if (hit) onPick.current(hit.object.userData.part as string);
    };
    renderer.domElement.addEventListener("pointerdown", down); renderer.domElement.addEventListener("pointerup", up);
    let travel = 0, last = performance.now(), slow = 0;
    renderer.setAnimationLoop((t) => {
      const wait = 1000 / QUALITY[step]!.fps;
      if (t - last < wait - 4) return;
      // a whole second of late pictures in a row means this device needs a simpler scene
      slow = t - last > wait * 1.9 && t - last < 1000 ? slow + (t - last) : Math.max(0, slow - 50);
      if (slow > 1000 && step < QUALITY.length - 1) { step++; slow = 0; setQuality(); }
      const dt = Math.min(0.1, (t - last) / 1000), f = now.current, ease = calm ? 1 : 1 - Math.exp(-dt * 4); last = t;
      for (const r of f.risks) {
        const { fill } = towers.get(r.part)!, h = Math.max(0.04, r.fill * 2.2);
        fill.scale.y += (h - fill.scale.y) * ease; fill.position.y = 0.17 + fill.scale.y / 2;
        (fill.material as THREE.MeshStandardMaterial).color.setHex(COLOR[r.level]);
      }
      f.carts.forEach((c, i) => {
        const m = carts[i]; if (!m) return;
        const goal = c.station ? x(order.get(c.station)!) : x(0) - 4.6 + i * 1.8;
        m.g.position.x += (goal - m.g.position.x) * ease * 0.5; m.load.visible = c.parts.length > 0;
        (m.lamp.material as THREE.MeshStandardMaterial).color.setHex(c.down ? (t % 800 < 400 || calm ? COLOR.red : 0x5b1a1b) : COLOR.green);
      });
      if (!f.stopped_by && !calm) travel += dt * 0.7;
      const len = wide + 3; units.forEach((u, i) => { u.position.x = ((travel + (i * len) / units.length) % len) - len / 2; });
      controls.update();
      if (narrow) { // slide along the line only, and stop at its ends
        const goal = new THREE.Vector3(Math.min(x(n - 1), Math.max(x(0) - 3, controls.target.x)), look.y, look.z), back = goal.clone().sub(controls.target);
        controls.target.copy(goal); cam.position.add(back); look.x = goal.x;
      }
      renderer.render(scene, cam);
    });
    return () => {
      renderer.setAnimationLoop(null); eyes.disconnect(); controls.dispose();
      scene.traverse((o) => { const m = o as THREE.Mesh; m.geometry?.dispose(); const k = m.material as THREE.Material | undefined; if (k) { (k as THREE.SpriteMaterial).map?.dispose(); k.dispose(); } });
      renderer.dispose(); renderer.domElement.remove();
    };
  }, [site]);
  return <div className="solid" ref={box} />;
}
