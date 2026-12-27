import * as T from 'three';
import { RectAreaLightUniformsLib } from 'three/addons/lights/RectAreaLightUniformsLib.js';

// Blender studio, in Y-up space: location, dimensions, flux, linear tint.
const panels = [
  [[-.55,1.05,.66],1.10,.73,18,[1,.924,.844]],
  [[.20,.69,-.70],1.28,.19,23,[.75,.86,1]],
  [[1,.38,.17],.32,.78,7,[.88,.94,1]],
  [[-1,.29,-.28],.16,.77,6,[.72,.83,1]],
  [[0,.21,1.24],1.22,.43,3,[1,.95,.9]]
];

export function studioRig(renderer, scene, root, assembled, separated) {
  RectAreaLightUniformsLib.init();
  const lights = panels.map(([,w,h,flux,rgb]) => {
    const lamp = new T.RectAreaLight(new T.Color(...rgb), flux/(Math.PI*w*h),w,h);
    scene.add(lamp);
    return lamp;
  });
  const lamp = new T.DirectionalLight(0xfff6e7, .66);
  lamp.castShadow = true;
  lamp.shadow.mapSize.set(1024,1024);
  lamp.shadow.bias = -.00015;
  scene.add(lamp, lamp.target);
  const surface = new T.MeshStandardMaterial({color:new T.Color(.036,.042,.05),roughness:.555,envMapIntensity:.25});
  const floor = new T.Mesh(new T.PlaneGeometry(1,1),surface);
  floor.rotation.x = -Math.PI/2;
  floor.receiveShadow = true;
  scene.add(floor);

  // Project the underside of the current assembly; short and long blur kernels
  // preserve contact under the feet while allowing a wide shadow under the motor.
  const size = 384;
  const mask = new T.WebGLRenderTarget(size,size);
  const depth = new T.MeshDepthMaterial({side:T.DoubleSide});
  const down = new T.OrthographicCamera(-1,1,1,-1,.001,2);
  down.up.set(0,0,1);
  const frame = new T.Box3();
  const center = new T.Vector3(), extent = new T.Vector3();
  const anchor = new T.Vector3();
  const bounds = new T.Vector3();
  const uniforms = {
    bottomMask: {value:mask.texture}, groundOrigin:{value:anchor}, roomSize:{value:1}
  };
  surface.onBeforeCompile = shader=>{
    Object.assign(shader.uniforms,uniforms);
    shader.vertexShader = 'varying vec3 tablePoint;\n'+shader.vertexShader.replace(
      '#include <begin_vertex>','#include <begin_vertex>\n tablePoint = (modelMatrix*vec4(position,1.)).xyz;');
    shader.fragmentShader = `
      varying vec3 tablePoint;
      uniform sampler2D bottomMask;
      uniform vec3 groundOrigin;
      uniform float roomSize;
      float shadowFootprint(vec2 uv) {
        if(any(greaterThan(abs(uv-.5), vec2(.495)))) return 1.;
        float sharp=textureLod(bottomMask,uv,2.).r;
        float mid=textureLod(bottomMask,uv,4.).r;
        float soft=textureLod(bottomMask,uv,5.4).r;
        return (1.-.57*sharp)*(1.-.46*mid)*(1.-.55*soft);
      }
      `+shader.fragmentShader.replace('#include <opaque_fragment>',`
      vec2 tableDelta=(tablePoint.xz-groundOrigin.xz)/roomSize;
      outgoingLight *= vec3(.49,.48,.46) * shadowFootprint(tableDelta/1.8+.5);
      outgoingLight = mix(outgoingLight,vec3(.01,.013,.016), smoothstep(.72,2.2,length(tableDelta)));
      #include <opaque_fragment>`);
  };
  mask.texture.generateMipmaps=true;
  mask.texture.minFilter=T.LinearMipmapLinearFilter;
  const color = new T.Color();
  let last = NaN;
  function project(gap, y) {
    const span=uniforms.roomSize.value;
    const before=renderer.getRenderTarget(), alpha=renderer.getClearAlpha();
    const oldMaterial=scene.overrideMaterial, auto=renderer.shadowMap.autoUpdate;
    const visible=scene.children.filter(o=>o!==root && !o.isLight && o.visible);
    const background=scene.background;
    renderer.getClearColor(color);
    try {
      visible.forEach(o=>o.visible=false);
      scene.background=null;
      renderer.shadowMap.autoUpdate=false;
      scene.overrideMaterial=depth;
      renderer.setClearColor(0,1);
      renderer.setRenderTarget(mask);
      Object.assign(down,{left:-span*.9,right:span*.9,top:span*.9,bottom:-span*.9,near:span*.001,far:span*.235});
      down.position.copy(anchor);down.position.y=y-span*.002;down.lookAt(anchor);
      down.updateProjectionMatrix();
      renderer.render(scene,down);
      last=gap;
    } finally {
      scene.overrideMaterial=oldMaterial;
      scene.background=background;
      renderer.setRenderTarget(before);renderer.setClearColor(color,alpha);
      renderer.shadowMap.autoUpdate=auto;
      visible.forEach(o=>o.visible=true);
    }
  }
  function update(t=0,ground=true,level) {
    frame.min.lerpVectors(assembled.min,separated.min,t);
    frame.max.lerpVectors(assembled.max,separated.max,t);
    frame.getCenter(center);frame.getSize(extent);
    const span=Math.max(extent.x,extent.y,extent.z,1e-4);
    lights.forEach((l,i)=>{
      const [offset,w,h]=panels[i];
      l.position.fromArray(offset).multiplyScalar(span).add(center);
      l.width=w*span;l.height=h*span;l.lookAt(center);
    });
    lamp.position.set(-.55,1.05,.66).multiplyScalar(span*1.9).add(center);
    lamp.target.position.copy(center);
    const r=span*.89;
    Object.assign(lamp.shadow.camera,{left:-r,right:r,top:r,bottom:-r,near:span*.1,far:span*5});
    lamp.shadow.camera.updateProjectionMatrix();lamp.shadow.normalBias=span*.0013;
    floor.visible=ground;
    if(!ground){last=NaN;return;}
    anchor.copy(center);anchor.y=(level??frame.min.y)-span*.0004;
    floor.scale.setScalar(span*100);
    floor.position.copy(anchor);
    uniforms.roomSize.value=span;
    if(t!==last)project(t,anchor.y);
  }
  // Sample the object's visible depth in camera space. This follows the
  // actual moving geometry, without baking shadows onto separated parts.
  const depthView = new T.WebGLRenderTarget(1,1);
  depthView.depthTexture = new T.DepthTexture(1,1,T.UnsignedIntType);
  const bufferSize = new T.Vector2();
  const projection = new T.Matrix4();
  const inverse = new T.Matrix4();
  const occ = {
    studioDepth:{value:depthView.depthTexture},
    studioScreen:{value:bufferSize}, studioProjection:{value:projection},
    studioInverse:{value:inverse},studioRadius:{value:assembled.getSize(bounds).length()*.045},
    studioAO:{value:1}
  };
  const samples = matchMedia('(pointer:coarse)').matches ? 12 : 24;
  // One orthographic depth tile per panel. Cache the atlas across view changes.
  // Only the rig and part transforms affect visibility from the light.
  const tile = samples===12 ? 256 : 512;
  const atlas = new T.WebGLRenderTarget(3*tile,2*tile);
  atlas.depthTexture = new T.DepthTexture(3*tile,2*tile,T.UnsignedIntType);
  atlas.depthTexture.compareFunction = T.LessEqualCompare;
  atlas.depthTexture.minFilter=atlas.depthTexture.magFilter=T.LinearFilter;
  const eye = new T.OrthographicCamera();
  const matrices = lights.map(()=>new T.Matrix4());
  const world = new T.Matrix4();
  Object.assign(occ,{panelDepth:{value:atlas.depthTexture},lightSpace:{value:matrices},studioWorld:{value:world}});
  const nodes=[];
  root.traverse(o=>{nodes.push({mesh:o,matrix:new T.Matrix4(),shown:false});});
  let cached = NaN;
  function panelDepth() {
    root.updateMatrixWorld();
    const span = Math.max(extent.x,extent.y,extent.z,1e-4);
    let dirty = span!==cached;
    for(const item of nodes) {
      const o=item.mesh;
      if (!item.matrix.equals(o.matrixWorld) || item.shown!==o.visible) {
        dirty=true; item.matrix.copy(o.matrixWorld); item.shown=o.visible;
      }
    }
    if(!dirty) return;
    const oldAuto = renderer.autoClear, show=floor.visible;
    try {
      floor.visible=false;
      renderer.autoClear=false;
      renderer.setRenderTarget(atlas);
      renderer.clear();
      const radius=span*.89;
      Object.assign(eye,{left:-radius,right:radius,top:radius,bottom:-radius,near:span*.1,far:span*3.9});
      eye.updateProjectionMatrix();
      lights.forEach((light,i)=>{
        eye.position.copy(light.position).sub(center).setLength(2*span).add(center);
        eye.lookAt(center);
        atlas.viewport.set(i%3*tile,Math.floor(i/3)*tile,tile,tile);
        renderer.setRenderTarget(atlas);
        renderer.render(scene,eye);
        matrices[i].multiplyMatrices(eye.projectionMatrix,eye.matrixWorldInverse);
      });
      cached=span;
    } finally {
      floor.visible=show;
      renderer.autoClear=oldAuto;
    }
  }
  const processed = new Set();
  function addAO(mat) {
    if (!mat.isMeshStandardMaterial || processed.has(mat)) return;
    processed.add(mat);
    const previous=mat.onBeforeCompile, key=mat.customProgramCacheKey();
    mat.customProgramCacheKey=()=>key+'-studioAO';
    mat.onBeforeCompile = (shader, renderer) => {
      previous.call(mat,shader,renderer);
      Object.assign(shader.uniforms,occ);
      if(mat!==surface) {
        const lightsChunk=T.ShaderChunk.lights_fragment_begin.replace(
          'rectAreaLight = rectAreaLights[ i ];',
          'rectAreaLight = rectAreaLights[ i ]; rectAreaLight.color *= panelTransmission(lightSpace[ i ],float(UNROLLED_LOOP_INDEX),-vViewPosition);');
        shader.fragmentShader=shader.fragmentShader.replace('#include <lights_fragment_begin>',lightsChunk);
      }
      shader.fragmentShader = `
        uniform float studioAO;
        uniform highp sampler2DShadow panelDepth;
        uniform mat4 lightSpace[5],studioWorld;
        float panelTransmission(mat4 lightMatrix,float index,vec3 eyePoint) {
          if(studioAO<.01) return 1.;
          vec3 st=(lightMatrix*studioWorld*vec4(eyePoint,1.)).xyz*.5+.5;
          vec2 cell=vec2(mod(index,3.),floor(index/3.));
          vec2 uv=(cell+st.xy)/vec2(3.,2.);
          vec2 texel=vec2(.33333,.5);
          float sum=0.;
          vec2 axis=vec2(.002,0.);
          for(int k=0;k<9;k++){
            float f=float(k)/8.;
            vec2 shift=axis*(1.+6.*f)*texel;
            sum+=texture(panelDepth,vec3(uv+shift,st.z-.0019-.006*f));
            axis=mat2(-.73737,.67549,-.67549,-.73737)*axis;
          }
          return .22+.78*(sum/9.);
        }
        uniform sampler2D studioDepth;
        uniform vec2 studioScreen;
        uniform mat4 studioProjection, studioInverse;
        uniform float studioRadius;
        float visibility(vec3 p, vec3 n) {
          if(studioAO<.01) return 1.;
          vec2 uv=gl_FragCoord.xy/studioScreen;
          float jitter=fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))));
          float phi=6.2831853*jitter;
          vec2 spoke=vec2(cos(phi),sin(phi));
          float scale=studioProjection[1][1]/max(.001,studioProjection[2][3]*p.z+studioProjection[3][3]);
          float reach=min(studioRadius,.42/scale);
          float weight=0.;
          for(int i=0;i<${samples};i++){
            float f=(float(i)+.65)/float(${samples});
            vec2 offset=spoke*(1.35+f*f*reach*scale*.25*studioScreen.y);
            vec2 st=uv+offset/studioScreen;
            float depthSample=texture2D(studioDepth,st).x;
            vec4 q=studioInverse*vec4(st*2.-1.,depthSample*2.-1.,1.);
            vec3 v=q.xyz/q.w-p;
            float dist=length(v);
            float nd=dot(n,v)/max(1.e-6,dist);
            weight+=max(0.,nd-.105)*(1.-smoothstep(.04*reach,reach,dist));
            spoke=mat2(-.73737,.67549,-.67549,-.73737)*spoke;
          }
          return exp2(-weight*5.2/float(${samples}));
        }
      `+shader.fragmentShader.replace('#include <opaque_fragment>',`
        outgoingLight*=visibility(-vViewPosition,nonPerturbedNormal);
        #include <opaque_fragment>`);
    };
  }
  root.traverse(o=>{if(o.isMesh) addAO(o.material);});
  addAO(surface);
  function draw(camera, enabled=true) {
    occ.studioAO.value=enabled?1:0;
    if (enabled) {
      renderer.getDrawingBufferSize(bufferSize);
      depthView.setSize(bufferSize.x,bufferSize.y);
      projection.copy(camera.projectionMatrix);inverse.copy(camera.projectionMatrixInverse);
      const before=renderer.getRenderTarget(), material=scene.overrideMaterial;
      const auto=renderer.shadowMap.autoUpdate;
      const hide=scene.children.filter(o=>o!==root && o!==floor && !o.isLight && o.visible);
      try {
        hide.forEach(o=>o.visible=false);
        scene.overrideMaterial=depth;
        renderer.shadowMap.autoUpdate=false;
        panelDepth();
        renderer.setRenderTarget(depthView);
        renderer.render(scene,camera);
        world.copy(camera.matrixWorld);
      } finally {
        scene.overrideMaterial=material;
        renderer.setRenderTarget(before);renderer.shadowMap.autoUpdate=auto;
        hide.forEach(o=>o.visible=true);
      }
    }
    renderer.render(scene,camera);
  }
  return {update, draw, floor, lights};
}
