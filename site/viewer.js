// three.js viewer for the CadQuery STL exports.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { STLLoader } from "three/addons/loaders/STLLoader.js";

const el = document.getElementById("viewer");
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
controls.autoRotate = true;
controls.autoRotateSpeed = 0.8;
controls.addEventListener("start", () => (controls.autoRotate = false));

const parts = [
  ["block", 0x9aa3ab, { metalness: 0.65, roughness: 0.38, transparent: true, opacity: 0.92 }],
  ["cells", 0x2e8b57, { metalness: 0.2, roughness: 0.45 }],
  ["busbars", 0xd4a017, { metalness: 0.8, roughness: 0.3 }],
];
const loader = new STLLoader();
Promise.all(parts.map(([name, color, opt]) => new Promise((res, rej) =>
  loader.load(`data/${name}.stl`, (geo) => {
    geo.computeVertexNormals();
    scene.add(new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color, ...opt })));
    res();
  }, undefined, rej)))).then(() => {
  el.innerHTML = "";
  el.appendChild(renderer.domElement);
  resize();
}).catch(() => { el.querySelector(".loading").textContent = "3D model unavailable"; });

function resize() {
  const w = el.clientWidth, h = el.clientHeight;
  renderer.setSize(w, h);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
}
window.addEventListener("resize", resize);
renderer.setAnimationLoop(() => { controls.update(); renderer.render(scene, camera); });
