import * as THREE from 'three';

export const LAYERS = [
  { id: 'skin', label: 'Skin and body form', checked: true },
  { id: 'skeleton', label: 'Bones (schematic)', checked: false },
  { id: 'organs', label: 'Major organs (schematic)', checked: true },
  { id: 'vessels', label: 'Blood vessels (schematic)', checked: true },
  { id: 'brain', label: 'Brain and spinal cord (schematic)', checked: true },
  { id: 'cognition', label: 'Cognitive regions (schematic)', checked: false },
  { id: 'eyes', label: 'Eyes', checked: true },
  { id: 'hair', label: 'Hair', checked: true },
  { id: 'molecules', label: 'Cell, DNA and RNA concepts', checked: false },
];

export const COGNITIVE_REGIONS = {
  prefrontal: {
    title: 'Prefrontal cortex',
    text: 'Contributes to planning, working memory and cognitive control as part of distributed networks; these functions are not isolated to one area.',
  },
  frontal: {
    title: 'Frontal cortex',
    text: 'Supports multiple processes, including action planning, movement and aspects of speech. The schematic does not encode detailed cortical areas.',
  },
  parietal: {
    title: 'Parietal cortex',
    text: 'Contributes to sensory integration, spatial attention and body representation through interacting networks.',
  },
  temporal: {
    title: 'Temporal cortex',
    text: 'Participates in auditory and language processing, object recognition and memory-related networks; functions vary across subregions.',
  },
  occipital: {
    title: 'Occipital cortex',
    text: 'Contains major visual-processing areas that interact with other cortical and subcortical regions.',
  },
  hippocampus: {
    title: 'Hippocampus',
    text: 'Contributes to episodic memory formation and spatial representations; this shape does not model memory or neural activity.',
  },
  amygdala: {
    title: 'Amygdala',
    text: 'Participates in salience detection and learning about affectively relevant events; it is not a single-purpose fear center.',
  },
  thalamus: {
    title: 'Thalamus',
    text: 'A set of nuclei involved in information routing and coordination with cortical networks.',
  },
  basalGanglia: {
    title: 'Basal ganglia',
    text: 'A group of circuits involved in action selection, learning and movement; no circuit dynamics are simulated.',
  },
  cerebellum: {
    title: 'Cerebellum',
    text: 'Supports movement coordination and contributes to prediction and learning across several domains.',
  },
  brainstem: {
    title: 'Brainstem',
    text: 'Contains pathways and nuclei involved in arousal, basic autonomic regulation and communication between brain and body.',
  },
};

export const EMOTIONS = [
  { id: 'joy', label: 'Joy', emoji: '😊', cues: ['smile may broaden', 'eyes may brighten', 'voice may sound more energetic'] },
  { id: 'sadness', label: 'Sadness', emoji: '😢', cues: ['mouth corners may lower', 'gaze may drop', 'voice may soften or slow'] },
  { id: 'anger', label: 'Anger', emoji: '😠', cues: ['brows may draw together', 'jaw may tense', 'voice may become louder or sharper'] },
  { id: 'fear', label: 'Fear', emoji: '😨', cues: ['eyes may widen', 'body may become still or guarded', 'voice may tighten'] },
  { id: 'disgust', label: 'Disgust', emoji: '🤢', cues: ['nose may wrinkle', 'upper lip may lift', 'body may lean away'] },
  { id: 'surprise', label: 'Surprise', emoji: '😮', cues: ['brows may rise', 'eyes may widen', 'mouth may open briefly'] },
  { id: 'trust', label: 'Trust', emoji: '🤝', cues: ['posture may appear open', 'gaze may be steady', 'voice may sound relaxed'] },
  { id: 'anticipation', label: 'Anticipation', emoji: '🤔', cues: ['attention may orient toward an expected event', 'posture may lean forward', 'speech may speed up'] },
  { id: 'love', label: 'Affection / love', emoji: '❤️', cues: ['warm facial expression may appear', 'voice may soften', 'proximity preferences vary by person and culture'] },
  { id: 'awe', label: 'Awe', emoji: '🤩', cues: ['eyes may widen', 'speech may pause', 'attention may focus on something perceived as vast or novel'] },
  { id: 'gratitude', label: 'Gratitude', emoji: '🙏', cues: ['smile may appear', 'head may nod', 'words of appreciation may be used'] },
  { id: 'curiosity', label: 'Curiosity', emoji: '🧐', cues: ['head may tilt', 'gaze may focus', 'questions or exploratory actions may increase'] },
  { id: 'confusion', label: 'Confusion', emoji: '😕', cues: ['brows may knit', 'head may tilt', 'speech may include pauses or clarification requests'] },
  { id: 'frustration', label: 'Frustration', emoji: '😣', cues: ['muscle tension may increase', 'sighing may occur', 'speech may become more clipped'] },
  { id: 'relief', label: 'Relief', emoji: '😌', cues: ['shoulders may relax', 'exhalation may lengthen', 'facial tension may decrease'] },
  { id: 'pride', label: 'Pride', emoji: '😌', cues: ['posture may become more upright', 'smile may appear', 'self-evaluation and context matter'] },
  { id: 'shame', label: 'Shame', emoji: '🫣', cues: ['gaze may avert', 'posture may contract', 'responses vary widely across people'] },
  { id: 'guilt', label: 'Guilt', emoji: '😔', cues: ['gaze may lower', 'voice may soften', 'words may focus on responsibility or repair'] },
  { id: 'grief', label: 'Grief', emoji: '🕊️', cues: ['expression and energy may vary', 'speech may pause', 'there is no single expected grief response'] },
  { id: 'calm', label: 'Calm', emoji: '😌', cues: ['breathing may appear steady', 'posture may be at ease', 'voice may be even'] },
  { id: 'boredom', label: 'Boredom', emoji: '🥱', cues: ['attention may drift', 'movement may decrease', 'yawning is not specific to boredom'] },
  { id: 'amusement', label: 'Amusement', emoji: '😄', cues: ['smile or laughter may occur', 'voice may become playful', 'humor depends on context'] },
  { id: 'embarrassment', label: 'Embarrassment', emoji: '😳', cues: ['smile may be brief', 'gaze may shift', 'blushing is variable and not required'] },
  { id: 'hope', label: 'Hope', emoji: '🌱', cues: ['attention may orient toward possible positive outcomes', 'speech may express goals', 'future expectations are personal'] },
  { id: 'compassion', label: 'Compassion', emoji: '🫶', cues: ['attentive listening may occur', 'voice may sound gentle', 'helping behavior depends on context and choice'] },
];

export const TOPICS = {
  overview: {
    title: 'Whole-body overview',
    text: 'A navigable concept map of selected adult anatomy. The geometry is procedural and is not a clinical or anatomical model.',
  },
  skin: {
    title: 'Skin, hair and eyes',
    text: 'The outer body surface, scalp hair and eyes are shown as separate visual layers. Texture, follicles, retinal structures and individual cells are not modeled.',
  },
  skeleton: {
    title: 'Skeleton and bones',
    text: 'A few major bones provide spatial context. Bone microstructure, joints, ligaments, marrow and variation across people are not represented.',
  },
  circulation: {
    title: 'Heart, blood and vessels',
    text: 'The heart and large vessel paths are illustrative only. There is no blood flow, pressure, oxygen transport, clotting or cardiovascular physiology simulation.',
  },
  organs: {
    title: 'Major internal organs',
    text: 'Selected organs are represented by simple shapes. Organ boundaries, tissue, ducts, function and anatomical variation are intentionally simplified.',
  },
  reproduction: {
    title: 'Reproductive anatomy',
    text: 'The selector changes a simplified internal-anatomy diagram. It is an educational placeholder, not a complete account of sex traits or individual anatomy.',
  },
  brain: {
    title: 'Brain and spinal cord',
    text: 'Select a cognitive region for a short research-grounded description. Cognition emerges from distributed, interacting networks; these shapes do not map every structure or emulate a brain.',
  },
  molecules: {
    title: 'Cell, DNA and RNA concepts',
    text: 'A magnified cell and nucleic-acid helix are conceptual symbols placed beside the body, not a scale-accurate map of cells or molecules in tissue.',
  },
};

const MATERIAL = {
  skin: 0xc98e72,
  bone: 0xe7d9bb,
  brain: 0xd9899d,
  heart: 0xc94b55,
  lung: 0xd98284,
  organ: 0xa97754,
  vessel: 0xc54852,
  vein: 0x5279a9,
  hair: 0x33231f,
  eye: 0xe7e2d5,
};

function mesh(geometry, color, options = {}) {
  return new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({
    color,
    roughness: 0.82,
    metalness: 0.02,
    transparent: options.opacity !== undefined && options.opacity < 1,
    opacity: options.opacity ?? 1,
    side: options.side ?? THREE.FrontSide,
  }));
}

function ellipsoid(parent, position, scale, color, options = {}) {
  const shape = mesh(new THREE.SphereGeometry(1, 24, 18), color, options);
  shape.position.set(...position);
  shape.scale.set(...scale);
  parent.add(shape);
  return shape;
}

function bone(parent, start, end, radius, color = MATERIAL.bone) {
  const from = new THREE.Vector3(...start);
  const to = new THREE.Vector3(...end);
  const direction = new THREE.Vector3().subVectors(to, from);
  const shape = mesh(new THREE.CylinderGeometry(radius, radius, direction.length(), 12), color);
  shape.position.copy(from).add(to).multiplyScalar(0.5);
  shape.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), direction.normalize());
  parent.add(shape);
  return shape;
}

function tube(parent, points, color, radius = 0.012) {
  const curve = new THREE.CatmullRomCurve3(points.map(point => new THREE.Vector3(...point)));
  const shape = mesh(new THREE.TubeGeometry(curve, 28, radius, 8, false), color);
  parent.add(shape);
  return shape;
}

function makeBody(appearance, reproductiveAnatomy) {
  const groups = Object.fromEntries(LAYERS.map(layer => [layer.id, new THREE.Group()]));
  const body = new THREE.Group();
  for (const [name, group] of Object.entries(groups)) {
    group.name = name;
    body.add(group);
  }

  const feminine = appearance === 'feminine';
  const shoulder = feminine ? 0.34 : 0.40;
  const hip = feminine ? 0.34 : 0.29;

  const skin = groups.skin;
  ellipsoid(skin, [0, 0.92, 0], [0.34, 0.57, 0.20], MATERIAL.skin);
  ellipsoid(skin, [0, 0.38, 0], [hip, 0.27, 0.19], MATERIAL.skin);
  ellipsoid(skin, [0, 1.63, 0], [0.19, 0.24, 0.18], MATERIAL.skin);
  bone(skin, [0, 1.38, 0], [0, 1.49, 0], 0.085, MATERIAL.skin);
  bone(skin, [-shoulder, 1.25, 0], [-0.48, 0.75, 0], 0.09, MATERIAL.skin);
  bone(skin, [shoulder, 1.25, 0], [0.48, 0.75, 0], 0.09, MATERIAL.skin);
  bone(skin, [-0.18, 0.24, 0], [-0.22, -0.75, 0], 0.12, MATERIAL.skin);
  bone(skin, [0.18, 0.24, 0], [0.22, -0.75, 0], 0.12, MATERIAL.skin);
  ellipsoid(skin, [-0.22, -0.83, 0.02], [0.12, 0.08, 0.24], MATERIAL.skin);
  ellipsoid(skin, [0.22, -0.83, 0.02], [0.12, 0.08, 0.24], MATERIAL.skin);

  const skeleton = groups.skeleton;
  ellipsoid(skeleton, [0, 1.65, 0], [0.16, 0.19, 0.15], MATERIAL.bone);
  bone(skeleton, [0, 1.43, 0], [0, 0.42, 0], 0.035);
  ellipsoid(skeleton, [0, 0.38, 0], [0.30, 0.12, 0.13], MATERIAL.bone);
  for (let index = 0; index < 6; index += 1) {
    const y = 1.24 - index * 0.11;
    const width = 0.18 + index * 0.012;
    ellipsoid(skeleton, [0, y, 0], [width, 0.024, 0.10], MATERIAL.bone);
  }
  bone(skeleton, [-0.10, 0.33, 0], [-0.17, -0.73, 0], 0.025);
  bone(skeleton, [0.10, 0.33, 0], [0.17, -0.73, 0], 0.025);
  bone(skeleton, [-shoulder, 1.22, 0], [-0.48, 0.75, 0], 0.025);
  bone(skeleton, [shoulder, 1.22, 0], [0.48, 0.75, 0], 0.025);

  const organs = groups.organs;
  ellipsoid(organs, [-0.07, 0.98, 0.08], [0.11, 0.16, 0.10], MATERIAL.heart);
  ellipsoid(organs, [-0.18, 1.03, 0], [0.12, 0.20, 0.08], MATERIAL.lung);
  ellipsoid(organs, [0.18, 1.03, 0], [0.12, 0.20, 0.08], MATERIAL.lung);
  ellipsoid(organs, [-0.17, 0.70, 0.02], [0.18, 0.11, 0.10], 0x76513b);
  ellipsoid(organs, [0.13, 0.70, 0.03], [0.11, 0.14, 0.09], MATERIAL.organ);
  ellipsoid(organs, [-0.20, 0.54, 0], [0.06, 0.10, 0.06], 0x815b62);
  ellipsoid(organs, [0.20, 0.54, 0], [0.06, 0.10, 0.06], 0x815b62);
  ellipsoid(organs, [0, 0.48, 0.10], [0.14, 0.08, 0.06], 0xd4a15b);
  if (reproductiveAnatomy === 'female') {
    ellipsoid(organs, [0, 0.31, 0.02], [0.07, 0.10, 0.06], 0xa85268);
    ellipsoid(organs, [-0.10, 0.34, 0.02], [0.045, 0.045, 0.04], 0xb86c7b);
    ellipsoid(organs, [0.10, 0.34, 0.02], [0.045, 0.045, 0.04], 0xb86c7b);
  } else if (reproductiveAnatomy === 'male') {
    ellipsoid(organs, [0, 0.25, 0.03], [0.07, 0.06, 0.055], 0x9f6570);
    ellipsoid(organs, [0, 0.34, 0.02], [0.055, 0.04, 0.045], 0xb17a7c);
  }

  const vessels = groups.vessels;
  tube(vessels, [[-0.07, 0.97, 0.11], [-0.03, 0.76, 0.12], [0, 0.50, 0.12], [0, 0.27, 0.10]], MATERIAL.vessel, 0.014);
  tube(vessels, [[-0.02, 0.80, 0.12], [-0.21, 0.69, 0.08], [-0.21, 0.51, 0.02]], MATERIAL.vessel, 0.009);
  tube(vessels, [[0.02, 0.80, 0.12], [0.20, 0.68, 0.08], [0.20, 0.51, 0.02]], MATERIAL.vein, 0.009);
  tube(vessels, [[0, 0.88, 0.10], [-0.29, 1.13, 0.02], [-0.40, 1.23, 0]], MATERIAL.vessel, 0.008);
  tube(vessels, [[0, 0.88, 0.10], [0.29, 1.13, 0.02], [0.40, 1.23, 0]], MATERIAL.vein, 0.008);
  tube(vessels, [[0, 0.27, 0.10], [-0.15, -0.15, 0.03], [-0.18, -0.72, 0]], MATERIAL.vessel, 0.009);
  tube(vessels, [[0, 0.27, 0.10], [0.15, -0.15, 0.03], [0.18, -0.72, 0]], MATERIAL.vessel, 0.009);

  const brain = groups.brain;
  ellipsoid(brain, [0, 1.69, 0], [0.13, 0.095, 0.12], MATERIAL.brain);
  for (const [x, y, z] of [[-0.055, 1.70, 0.06], [0.055, 1.70, 0.06], [-0.06, 1.66, -0.04], [0.06, 1.66, -0.04]]) {
    ellipsoid(brain, [x, y, z], [0.055, 0.045, 0.06], 0xe4a1ad);
  }
  bone(brain, [0, 1.59, 0], [0, 1.35, 0], 0.018, 0xd7b5c3);

  const cognition = groups.cognition;
  const regionShapes = [
    ['prefrontal', [0, 1.72, 0.105], [0.072, 0.042, 0.028], 0xe2a65f],
    ['frontal', [0, 1.75, 0.045], [0.092, 0.045, 0.052], 0xe8c36c],
    ['parietal', [0, 1.75, -0.035], [0.088, 0.042, 0.048], 0x75b9a2],
    ['temporal', [-0.086, 1.675, 0.005], [0.035, 0.044, 0.07], 0x6da4d1],
    ['temporal', [0.086, 1.675, 0.005], [0.035, 0.044, 0.07], 0x6da4d1],
    ['occipital', [0, 1.70, -0.095], [0.062, 0.045, 0.028], 0x9b86c8],
    ['hippocampus', [-0.045, 1.655, -0.01], [0.022, 0.018, 0.04], 0xd97b8f],
    ['hippocampus', [0.045, 1.655, -0.01], [0.022, 0.018, 0.04], 0xd97b8f],
    ['amygdala', [-0.05, 1.65, 0.055], [0.02, 0.02, 0.022], 0xc77555],
    ['amygdala', [0.05, 1.65, 0.055], [0.02, 0.02, 0.022], 0xc77555],
    ['thalamus', [0, 1.67, 0.005], [0.028, 0.024, 0.03], 0x75a8be],
    ['basalGanglia', [0, 1.65, -0.025], [0.035, 0.018, 0.025], 0x9eae68],
    ['cerebellum', [0, 1.615, -0.105], [0.065, 0.035, 0.032], 0xc88d65],
    ['brainstem', [0, 1.57, -0.005], [0.025, 0.055, 0.028], 0x9f738c],
  ];
  for (const [name, position, scale, color] of regionShapes) {
    const region = ellipsoid(cognition, position, scale, color, { opacity: 0.9 });
    region.name = name;
  }

  const eyes = groups.eyes;
  for (const side of [-1, 1]) {
    ellipsoid(eyes, [side * 0.075, 1.67, 0.145], [0.035, 0.025, 0.018], MATERIAL.eye);
    ellipsoid(eyes, [side * 0.075, 1.67, 0.162], [0.012, 0.015, 0.008], 0x405e78);
    ellipsoid(eyes, [side * 0.075, 1.67, 0.168], [0.005, 0.008, 0.004], 0x171b22);
  }

  const hair = groups.hair;
  ellipsoid(hair, [0, 1.78, -0.005], [0.19, 0.11, 0.18], MATERIAL.hair);

  const molecules = groups.molecules;
  const cellCenter = new THREE.Vector3(0.78, 0.55, 0);
  ellipsoid(molecules, cellCenter.toArray(), [0.22, 0.22, 0.22], 0x7db7ad, { opacity: 0.55 });
  ellipsoid(molecules, [0.78, 0.55, 0.16], [0.07, 0.07, 0.07], 0x8e81b8);
  ellipsoid(molecules, [0.88, 0.62, 0.08], [0.035, 0.025, 0.03], 0xe6be72);

  const helixA = [];
  const helixB = [];
  const helixRungs = [];
  for (let index = 0; index <= 36; index += 1) {
    const t = index / 36;
    const y = 0.95 - t * 0.72;
    const angle = t * Math.PI * 8;
    helixA.push([0.75 + Math.cos(angle) * 0.10, y, 0.02 + Math.sin(angle) * 0.04]);
    helixB.push([0.75 + Math.cos(angle + Math.PI) * 0.10, y, 0.02 + Math.sin(angle + Math.PI) * 0.04]);
    if (index % 4 === 0) {
      helixRungs.push([helixA.at(-1), helixB.at(-1)]);
    }
  }
  tube(molecules, helixA, 0x5ba7cf, 0.012);
  tube(molecules, helixB, 0xe3a05d, 0.012);
  for (const [start, end] of helixRungs) {
    bone(molecules, start, end, 0.006, 0xb5c8d0);
  }
  tube(molecules, [[1.05, 0.75, 0], [1.12, 0.65, 0.03], [1.05, 0.55, -0.02], [1.12, 0.45, 0.03]], 0xa995d0, 0.011);

  return { body, groups };
}

export function createHuman(appearance, reproductiveAnatomy) {
  return makeBody(appearance, reproductiveAnatomy);
}
