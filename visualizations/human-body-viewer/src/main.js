import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { createHuman, COGNITIVE_REGIONS, EMOTIONS, LAYERS, TOPICS } from './anatomy.js';
import './style.css';

const canvas = document.querySelector('#anatomy-canvas');
const errorPanel = document.querySelector('#scene-error');
const layerControls = document.querySelector('#layer-controls');
const topicCard = document.querySelector('#topic-card');
const sceneSelect = document.querySelector('#system-select');
const regionSelect = document.querySelector('#region-select');
const regionCard = document.querySelector('#region-card');
const emotionSelect = document.querySelector('#emotion-select');
const emotionCard = document.querySelector('#emotion-card');
const resetButton = document.querySelector('#reset-view');
const state = { appearance: 'masculine', reproductiveAnatomy: 'male' };
const visibleLayers = new Map(LAYERS.map(layer => [layer.id, layer.checked]));

for (const [id, region] of Object.entries(COGNITIVE_REGIONS)) {
  const option = document.createElement('option');
  option.value = id;
  option.textContent = region.title;
  regionSelect.append(option);
}
const noEmotion = document.createElement('option');
noEmotion.value = '';
noEmotion.textContent = 'No expression selected';
emotionSelect.append(noEmotion);
for (const emotion of EMOTIONS) {
  const option = document.createElement('option');
  option.value = emotion.id;
  option.textContent = `${emotion.emoji} ${emotion.label}`;
  emotionSelect.append(option);
}

let renderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false });
} catch {
  errorPanel.hidden = false;
  canvas.hidden = true;
}

if (renderer) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color('#101923');
  const camera = new THREE.PerspectiveCamera(36, 1, 0.1, 100);
  camera.position.set(3.2, 1.8, 4.7);

  const controls = new OrbitControls(camera, renderer.domElement);
  controls.target.set(0.25, 0.52, 0);
  controls.enableDamping = true;
  controls.dampingFactor = 0.07;
  controls.minDistance = 2.4;
  controls.maxDistance = 8;

  scene.add(new THREE.HemisphereLight(0xc9d8e6, 0x273342, 2.1));
  const keyLight = new THREE.DirectionalLight(0xffffff, 3.2);
  keyLight.position.set(3, 5, 4);
  scene.add(keyLight);
  const fillLight = new THREE.DirectionalLight(0x739ab8, 1.2);
  fillLight.position.set(-4, 2, -2);
  scene.add(fillLight);

  const ground = new THREE.Mesh(
    new THREE.CircleGeometry(1.7, 64),
    new THREE.MeshStandardMaterial({ color: 0x1b2a36, roughness: 1 }),
  );
  ground.rotation.x = -Math.PI / 2;
  ground.position.y = -0.94;
  scene.add(ground);

  let anatomy;
  function rebuildAnatomy() {
    if (anatomy) scene.remove(anatomy.body);
    anatomy = createHuman(state.appearance, state.reproductiveAnatomy);
    for (const layer of LAYERS) anatomy.groups[layer.id].visible = visibleLayers.get(layer.id);
    scene.add(anatomy.body);
    highlightRegion(regionSelect.value);
  }

  function renderTopic(id) {
    const topic = TOPICS[id] ?? TOPICS.overview;
    const title = document.createElement('h2');
    title.textContent = topic.title;
    const text = document.createElement('p');
    text.textContent = topic.text;
    topicCard.replaceChildren(title, text);
  }

  function renderRegion(id) {
    const region = COGNITIVE_REGIONS[id];
    if (!region) return;
    const title = document.createElement('h2');
    title.textContent = region.title;
    const text = document.createElement('p');
    text.textContent = region.text;
    regionCard.replaceChildren(title, text);
    if (!visibleLayers.get('cognition')) {
      visibleLayers.set('cognition', true);
      const checkbox = layerControls.querySelector('input[aria-label="Show Cognitive regions (schematic)"]');
      if (checkbox) checkbox.checked = true;
      if (anatomy) anatomy.groups.cognition.visible = true;
    }
    highlightRegion(id);
  }

  function highlightRegion(id) {
    if (!anatomy) return;
    for (const region of anatomy.groups.cognition.children) {
      region.material.emissive.setHex(region.name === id ? 0x40331b : 0x000000);
      region.material.emissiveIntensity = region.name === id ? 0.8 : 0;
    }
  }

  function renderEmotion(id) {
    const emotion = EMOTIONS.find(item => item.id === id);
    const title = document.createElement('h2');
    const text = document.createElement('p');
    if (!emotion) {
      title.textContent = 'No synthetic expression selected';
      text.textContent = 'Choose a label to view example cues. No sensors, face analysis or emotion inference are used.';
      emotionCard.replaceChildren(title, text);
      return;
    }
    title.textContent = `${emotion.emoji} ${emotion.label}`;
    text.textContent = 'Possible cues (not universal):';
    const list = document.createElement('ul');
    for (const cue of emotion.cues) {
      const item = document.createElement('li');
      item.textContent = cue;
      list.append(item);
    }
    emotionCard.replaceChildren(title, text, list);
  }

  for (const layer of LAYERS) {
    const label = document.createElement('label');
    label.className = 'layer-toggle';
    const checkbox = document.createElement('input');
    checkbox.type = 'checkbox';
    checkbox.checked = layer.checked;
    checkbox.setAttribute('aria-label', `Show ${layer.label}`);
    checkbox.addEventListener('change', () => {
      visibleLayers.set(layer.id, checkbox.checked);
      if (anatomy) anatomy.groups[layer.id].visible = checkbox.checked;
      if (layer.id === 'cognition') {
        if (checkbox.checked) renderRegion(regionSelect.value);
        else regionCard.replaceChildren();
      }
    });
    const text = document.createElement('span');
    text.textContent = layer.label;
    label.append(checkbox, text);
    layerControls.append(label);
  }

  document.querySelectorAll('[data-appearance]').forEach(button => {
    button.addEventListener('click', () => {
      state.appearance = button.dataset.appearance;
      document.querySelectorAll('[data-appearance]').forEach(option => {
        option.setAttribute('aria-pressed', String(option === button));
      });
      rebuildAnatomy();
    });
  });

  document.querySelectorAll('[data-anatomy]').forEach(button => {
    button.addEventListener('click', () => {
      state.reproductiveAnatomy = button.dataset.anatomy;
      document.querySelectorAll('[data-anatomy]').forEach(option => {
        option.setAttribute('aria-pressed', String(option === button));
      });
      rebuildAnatomy();
    });
  });

  sceneSelect.addEventListener('change', () => renderTopic(sceneSelect.value));
  regionSelect.addEventListener('change', () => renderRegion(regionSelect.value));
  emotionSelect.addEventListener('change', () => renderEmotion(emotionSelect.value));
  resetButton.addEventListener('click', () => {
    camera.position.set(3.2, 1.8, 4.7);
    controls.target.set(0.25, 0.52, 0);
    controls.update();
  });

  function resize() {
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (width === 0 || height === 0) return;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
  }

  rebuildAnatomy();
  renderTopic(sceneSelect.value);
  renderRegion(regionSelect.value);
  renderEmotion(emotionSelect.value);
  window.addEventListener('resize', resize);
  resize();
  renderer.setAnimationLoop(() => {
    controls.update();
    renderer.render(scene, camera);
  });
}
