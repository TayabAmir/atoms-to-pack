// three.js viewer for the CadQuery STL exports.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { STLLoader } from "three/addons/loaders/STLLoader.js";

const el = document.getElementById("viewer");
const BUILD = document.querySelector('meta[name="build"]')?.content ?? "";
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
renderer.setPixelRatio(window.devicePixelRatio);
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(35, 1, 1, 5000);
camera.up.set(0, 0, 1);
camera.position.set(150, -175, 125);
scene.add(new THREE.HemisphereLight(0xffffff, 0x8a8f96, 1.4));
const sun = new THREE.DirectionalLight(0xffffff, 1.6);
sun.position.set(150, -100, 300);
scene.add(sun);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
// Respect the OS "reduce motion" setting: no auto-rotation.
controls.autoRotate = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
controls.autoRotateSpeed = 0.8;
controls.addEventListener("start", () => (controls.autoRotate = false));

const parts = [
  ["block", 0xc4c4cc, { metalness: 0.55, roughness: 0.45 }],
  ["cells", 0x3f3f46, { metalness: 0.2, roughness: 0.5 }],
  ["busbars", 0x2563eb, { metalness: 0.3, roughness: 0.4 }],
];
const loader = new STLLoader();
Promise.all(parts.map(([name, color, opt]) => new Promise((res, rej) =>
  loader.load(`data/${name}.stl?v=${BUILD}`, (geo) => {
    geo.computeVertexNormals();
    scene.add(new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color, ...opt })));
    res();
  }, undefined, rej)))).then(() => {
  el.innerHTML = "";
  el.appendChild(renderer.domElement);
  resize();
}).catch(() => { el.querySelector(".loading").textContent = "3D model could not be loaded"; });

function resize() {
  const w = el.clientWidth, h = el.clientHeight;
  renderer.setSize(w, h);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
}
window.addEventListener("resize", resize);
renderer.setAnimationLoop(() => { controls.update(); renderer.render(scene, camera); });
