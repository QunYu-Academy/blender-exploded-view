// HDR studio environment and fine surface relief for real-time inspection.
import { EXRLoader } from 'three/addons/loaders/EXRLoader.js';
import { DataTexture, DataUtils, HalfFloatType, EquirectangularReflectionMapping, LinearSRGBColorSpace } from 'three';

export function lightStudio(scene, pmrem, data) {
  const exr = new EXRLoader().parse(data);
  // Bound very bright softbox pixels before prefiltering. Keep hue and linear midtones.
  const half = exr.type === HalfFloatType;
  for (let i = 0; i < exr.data.length; i += 4) {
    const peak = Math.max(exr.data[i], exr.data[i+1], exr.data[i+2]);
    const power = half ? DataUtils.fromHalfFloat(peak) : peak;
    if (power > 5) {
      const ratio = (5 + Math.log1p(power - 5)) / power;
      for (let k = i; k < i + 3; k++) {
        exr.data[k] = half ? DataUtils.toHalfFloat(DataUtils.fromHalfFloat(exr.data[k]) * ratio) : exr.data[k] * ratio;
      }
    }
  }
  const hdr = new DataTexture(exr.data, exr.width, exr.height, exr.format, exr.type);
  hdr.colorSpace = LinearSRGBColorSpace;
  hdr.mapping = EquirectangularReflectionMapping;
  hdr.needsUpdate = true;
  const filtered = pmrem.fromEquirectangular(hdr);
  scene.environment = filtered.texture;
  scene.environmentIntensity = 0.83;
  scene.environmentRotation.y = 65 * Math.PI / 180;
  hdr.dispose();
  return filtered;
}

// Object-space grain stays attached to the part as it moves. At a distance
// fade it out to avoid shimmering. Leave authored normal and bump maps intact.
export function finishStudio(mat, finish) {
  const strength = {enamel: 0.056, machined: 0.018, rubber: 0.026, cast: 0.083}[finish];
  if (!strength || mat.normalMap || mat.bumpMap || !mat.isMeshStandardMaterial) return;
  mat.customProgramCacheKey = () => 'studio-' + finish;
  mat.onBeforeCompile = (shader) => {
    const varying = 'varying vec3 studioPos;\n';
    shader.vertexShader = varying + shader.vertexShader.replace(
      '#include <begin_vertex>', '#include <begin_vertex>\n studioPos = position * 1000.;');
    const cell = finish === 'machined' ? 'vec3(6.,.6,.6)' : 'vec3(2.7)';
    shader.fragmentShader = varying + `
      float studioHash(vec3 q) {
        q = fract(q * vec3(.107,.103,.109));
        q += dot(q, q.zxy + 32.13);
        return fract(q.x * (q.z + q.y));
      }
    ` + shader.fragmentShader.replace('#include <normal_fragment_maps>', `
      #include <normal_fragment_maps>
      vec3 sp = studioPos * ${cell};
      float fade = 1. - smoothstep(.8, 5., length(fwidth(sp)));
      vec3 grain = vec3(studioHash(floor(sp)), studioHash(floor(sp)+23.), studioHash(floor(sp)-35.)) - .5;
      normal = normalize(normal + mat3(viewMatrix) * grain * ${strength} * fade);
    `);
  };
}
