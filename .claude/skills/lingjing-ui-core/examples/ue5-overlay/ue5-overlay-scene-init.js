/**
 * UE5 Overlay 默认三维场景初始化（共享模块）
 * 用法：
 *   <script type="importmap">{ "imports": { "three": "https://esm.sh/three@0.160.0",
 *     "three/addons/": "https://esm.sh/three@0.160.0/examples/jsm/" } }</script>
 *   <script type="module">
 *     import { initScene } from './ue5-overlay-scene-init.js';
 *     initScene(document.querySelector('.ue5-overlay-scene-canvas'));
 *   </script>
 */
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

export function initScene(canvas) {
  if (!canvas) { console.warn('[UE5-Scene] canvas not found'); return null; }

  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x070b12);
  scene.fog = new THREE.Fog(0x070b12, 30, 130);

  const camera = new THREE.PerspectiveCamera(48, 2, 0.5, 300);
  camera.position.set(16, 12, 20);
  camera.lookAt(0, 4, -2);

  const controls = new OrbitControls(camera, canvas);
  controls.target.set(0, 4, -2);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.minDistance = 14;
  controls.maxDistance = 55;
  controls.maxPolarAngle = Math.PI * 0.62;
  controls.minPolarAngle = 0.3;
  controls.autoRotate = true;
  controls.autoRotateSpeed = 0.15;
  controls.update();

  // 光照
  scene.add(new THREE.AmbientLight(0x335577, 1.8));
  const sun = new THREE.DirectionalLight(0x88bbff, 1.2);
  sun.position.set(30, 40, 10);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024);
  sun.shadow.camera.near = 1;
  sun.shadow.camera.far = 120;
  sun.shadow.camera.left = -35; sun.shadow.camera.right = 35;
  sun.shadow.camera.top = 35; sun.shadow.camera.bottom = -35;
  scene.add(sun);

  // 地面 + 网格
  const ground = new THREE.Mesh(
    new THREE.PlaneGeometry(100, 100),
    new THREE.MeshStandardMaterial({ color: 0x1a2838, roughness: 0.8, metalness: 0.1 })
  );
  ground.rotation.x = -Math.PI / 2;
  ground.receiveShadow = true;
  scene.add(ground);
  scene.add(new THREE.PolarGridHelper(44, 48, 24, 128, 0x336699, 0x336699));

  // 车间主体
  const hangar = new THREE.Mesh(
    new THREE.BoxGeometry(20, 8, 16),
    new THREE.MeshStandardMaterial({ color: 0x335577, roughness: 0.35, metalness: 0.8, emissive: 0x1a3355, emissiveIntensity: 0.4 })
  );
  hangar.position.set(0, 4, -2);
  hangar.castShadow = true; hangar.receiveShadow = true;
  scene.add(hangar);
  hangar.add(new THREE.LineSegments(
    new THREE.EdgesGeometry(hangar.geometry),
    new THREE.LineBasicMaterial({ color: 0x88bbff, transparent: true, opacity: 0.55 })
  ));

  // 工位
  const stations = [
    { w: 3.5, h: 3, d: 3.5, x: -8, z: 6, col: 0x4477aa },
    { w: 4, h: 2, d: 5, x: -3, z: 7, col: 0x3a6699 },
    { w: 3, h: 4, d: 3, x: 4, z: 6, col: 0x4a7aaa },
    { w: 5, h: 2.5, d: 4, x: 9, z: 5, col: 0x336699 },
    { w: 2.5, h: 3.5, d: 2.5, x: -9, z: -7, col: 0x3e6ea0 },
    { w: 3, h: 2, d: 3, x: 5, z: -6, col: 0x4080b0 },
    { w: 4, h: 3, d: 4, x: 0, z: -8, col: 0x3878a8 }
  ];
  stations.forEach(function(s) {
    const m = new THREE.Mesh(
      new THREE.BoxGeometry(s.w, s.h, s.d),
      new THREE.MeshStandardMaterial({ color: s.col, roughness: 0.4, metalness: 0.65, emissive: s.col, emissiveIntensity: 0.18 })
    );
    m.position.set(s.x, s.h / 2, s.z);
    m.castShadow = true; m.receiveShadow = true;
    scene.add(m);
    const strip = new THREE.Mesh(
      new THREE.BoxGeometry(s.w * 0.85, 0.12, s.d * 0.85),
      new THREE.MeshStandardMaterial({ color: 0x88ccff, roughness: 0.15, metalness: 0.2, emissive: 0x5599dd, emissiveIntensity: 0.6 })
    );
    strip.position.set(s.x, s.h + 0.08, s.z);
    scene.add(strip);
  });

  // 中心标记球
  const sphere = new THREE.Mesh(
    new THREE.SphereGeometry(0.5, 32, 32),
    new THREE.MeshStandardMaterial({ color: 0xff8844, roughness: 0.2, metalness: 0.1, emissive: 0xff4400, emissiveIntensity: 1.5 })
  );
  sphere.position.set(0, 0.5, 0);
  scene.add(sphere);

  // 语义色点光源
  scene.add(new THREE.PointLight(0xff4466, 30, 35, -5, 5, 5));
  scene.add(new THREE.PointLight(0xff9944, 24, 30, 5, 3, 6));
  scene.add(new THREE.PointLight(0x4499ff, 32, 38, 0, 6, -4));

  // 响应式
  function resize() {
    const w = canvas.clientWidth;
    const h = canvas.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / Math.max(h, 1);
    camera.updateProjectionMatrix();
  }
  window.addEventListener('resize', resize);
  resize();

  // 渲染循环
  function animate() {
    requestAnimationFrame(animate);
    controls.update();
    renderer.render(scene, camera);
  }
  animate();

  // 面板 hover 时暂停自动旋转
  document.querySelectorAll('.ue5-overlay-panel, .ue5-overlay-system-bar, .ue5-overlay-bottom-dock').forEach(function(el) {
    el.addEventListener('mouseenter', function() { controls.autoRotate = false; });
    el.addEventListener('mouseleave', function() { controls.autoRotate = true; });
  });

  // 清理
  function dispose() {
    renderer.dispose();
    controls.dispose();
  }
  window.addEventListener('beforeunload', dispose);

  return { renderer, scene, camera, controls, dispose };
}
