(function () {
  "use strict";

  const ERAS = [
    {
      id: "toad",
      name: "Era 1: Toad Village (Medieval)",
      song: "Sn0bM",
      skyTop: [0.16, 0.36, 0.68],
      skyBot: [0.46, 0.72, 0.92],
      fogColor: [0.42, 0.67, 0.88],
      floorKind: "medieval",
      accent: "#22c55e",
    },
    {
      id: "twister",
      name: "Era 2: Time Twister Hub",
      song: "Sn02M",
      skyTop: [0.06, 0.05, 0.18],
      skyBot: [0.22, 0.12, 0.38],
      fogColor: [0.17, 0.10, 0.32],
      floorKind: "warp",
      accent: "#a855f7",
    },
    {
      id: "tomb",
      name: "Era 3: Tomb Time (Egito)",
      song: "Sn0iM",
      skyTop: [0.28, 0.13, 0.05],
      skyBot: [0.85, 0.56, 0.25],
      fogColor: [0.68, 0.45, 0.22],
      floorKind: "egypt",
      accent: "#f59e0b",
    },
  ];

  // Minimal 4x4 Column-Major Matrix Helpers
  function mat4Identity(out) {
    out.fill(0);
    out[0] = out[5] = out[10] = out[15] = 1;
    return out;
  }

  function mat4Perspective(out, fovyRad, aspect, near, far) {
    const f = 1.0 / Math.tan(fovyRad * 0.5);
    const nf = 1.0 / (near - far);
    out.fill(0);
    out[0] = f / aspect;
    out[5] = f;
    out[10] = (far + near) * nf;
    out[11] = -1;
    out[14] = (2 * far * near) * nf;
    return out;
  }

  function mat4LookAt(out, eye, center, up) {
    let zx = eye[0] - center[0], zy = eye[1] - center[1], zz = eye[2] - center[2];
    let len = Math.hypot(zx, zy, zz) || 1;
    zx /= len; zy /= len; zz /= len;

    let xx = up[1] * zz - up[2] * zy;
    let xy = up[2] * zx - up[0] * zz;
    let xz = up[0] * zy - up[1] * zx;
    len = Math.hypot(xx, xy, xz) || 1;
    xx /= len; xy /= len; xz /= len;

    const yx = zy * xz - zz * xy;
    const yy = zz * xx - zx * xz;
    const yz = zx * xy - zy * xx;

    out[0] = xx; out[1] = yx; out[2] = zx; out[3] = 0;
    out[4] = xy; out[5] = yy; out[6] = zy; out[7] = 0;
    out[8] = xz; out[9] = yz; out[10] = zz; out[11] = 0;
    out[12] = -(xx * eye[0] + xy * eye[1] + xz * eye[2]);
    out[13] = -(yx * eye[0] + yy * eye[1] + yz * eye[2]);
    out[14] = -(zx * eye[0] + zy * eye[1] + zz * eye[2]);
    out[15] = 1;
    return out;
  }

  function mat4Multiply(out, a, b) {
    const a00 = a[0], a01 = a[1], a02 = a[2], a03 = a[3];
    const a10 = a[4], a11 = a[5], a12 = a[6], a13 = a[7];
    const a20 = a[8], a21 = a[9], a22 = a[10], a23 = a[11];
    const a30 = a[12], a31 = a[13], a32 = a[14], a33 = a[15];
    for (let i = 0; i < 4; i++) {
      const b0 = b[i * 4], b1 = b[i * 4 + 1], b2 = b[i * 4 + 2], b3 = b[i * 4 + 3];
      out[i * 4] = b0 * a00 + b1 * a10 + b2 * a20 + b3 * a30;
      out[i * 4 + 1] = b0 * a01 + b1 * a11 + b2 * a21 + b3 * a31;
      out[i * 4 + 2] = b0 * a02 + b1 * a12 + b2 * a22 + b3 * a32;
      out[i * 4 + 3] = b0 * a03 + b1 * a13 + b2 * a23 + b3 * a33;
    }
    return out;
  }

  function mat4ModelTRS(out, x, y, z, yawRad, sx, sy, sz) {
    const c = Math.cos(yawRad);
    const s = Math.sin(yawRad);
    out[0] = c * sx; out[1] = 0; out[2] = -s * sx; out[3] = 0;
    out[4] = 0; out[5] = sy; out[6] = 0; out[7] = 0;
    out[8] = s * sz; out[9] = 0; out[10] = c * sz; out[11] = 0;
    out[12] = x; out[13] = y; out[14] = z; out[15] = 1;
    return out;
  }

  function compileShader(gl, type, src) {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
      throw new Error(gl.getShaderInfoLog(sh) || "Shader compile error");
    }
    return sh;
  }

  function createProgram(gl, vsSrc, fsSrc) {
    const pr = gl.createProgram();
    gl.attachShader(pr, compileShader(gl, gl.VERTEX_SHADER, vsSrc));
    gl.attachShader(pr, compileShader(gl, gl.FRAGMENT_SHADER, fsSrc));
    gl.linkProgram(pr);
    if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) {
      throw new Error(gl.getProgramInfoLog(pr) || "Program link error");
    }
    return pr;
  }

  function createCanvasTexture(gl, size, drawFn, nearest = true, repeat = false) {
    const c = document.createElement("canvas");
    c.width = size;
    c.height = size;
    const ctx = c.getContext("2d");
    drawFn(ctx, size);
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, 0);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, c);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, nearest ? gl.NEAREST : gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, nearest ? gl.NEAREST : gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, repeat ? gl.REPEAT : gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, repeat ? gl.REPEAT : gl.CLAMP_TO_EDGE);
    return tex;
  }

  function buildProceduralTextures(gl) {
    const textures = {};
    textures.wood = createCanvasTexture(gl, 64, (g, S) => {
      g.fillStyle = "#9c5c26";
      g.fillRect(0, 0, S, S);
      g.fillStyle = "#7a4317";
      for (let i = 0; i < 6; i++) g.fillRect(0, i * 11, S, 2);
      g.strokeStyle = "#4d270a";
      g.lineWidth = 6;
      g.strokeRect(3, 3, S - 6, S - 6);
      g.beginPath();
      g.moveTo(6, 6); g.lineTo(S - 6, S - 6);
      g.moveTo(S - 6, 6); g.lineTo(6, S - 6);
      g.stroke();
      g.fillStyle = "#d99a54";
      g.fillRect(8, 8, S - 16, 4);
    });
    textures.bounce = createCanvasTexture(gl, 64, (g, S) => {
      g.fillStyle = "#b45309";
      g.fillRect(0, 0, S, S);
      g.strokeStyle = "#fbbf24";
      g.lineWidth = 6;
      g.strokeRect(3, 3, S - 6, S - 6);
      g.fillStyle = "#fef08a";
      g.beginPath();
      g.moveTo(32, 12); g.lineTo(50, 32); g.lineTo(39, 32);
      g.lineTo(39, 52); g.lineTo(25, 52); g.lineTo(25, 32); g.lineTo(14, 32);
      g.closePath();
      g.fill();
    });
    textures.tnt = createCanvasTexture(gl, 64, (g, S) => {
      g.fillStyle = "#dc2626";
      g.fillRect(0, 0, S, S);
      g.strokeStyle = "#7f1d1d";
      g.lineWidth = 5;
      g.strokeRect(2, 2, S - 4, S - 4);
      g.fillStyle = "#fef3c7";
      g.fillRect(4, 20, S - 8, 24);
      g.fillStyle = "#991b1b";
      g.font = "bold 20px monospace";
      g.textAlign = "center";
      g.textBaseline = "middle";
      g.fillText("TNT", 32, 33);
    });
    textures.tntFlash = createCanvasTexture(gl, 64, (g, S) => {
      g.fillStyle = "#fef08a";
      g.fillRect(0, 0, S, S);
      g.strokeStyle = "#ea580c";
      g.lineWidth = 6;
      g.strokeRect(3, 3, S - 6, S - 6);
      g.fillStyle = "#dc2626";
      g.font = "bold 28px monospace";
      g.textAlign = "center";
      g.textBaseline = "middle";
      g.fillText("!", 32, 33);
    });
    textures.nitro = createCanvasTexture(gl, 64, (g, S) => {
      g.fillStyle = "#16a34a";
      g.fillRect(0, 0, S, S);
      g.strokeStyle = "#064e3b";
      g.lineWidth = 5;
      g.strokeRect(2, 2, S - 4, S - 4);
      g.fillStyle = "#ecfccb";
      g.fillRect(4, 21, S - 8, 22);
      g.fillStyle = "#14532d";
      g.font = "bold 14px monospace";
      g.textAlign = "center";
      g.textBaseline = "middle";
      g.fillText("NITRO", 32, 33);
    });
    textures.wumpa = createCanvasTexture(gl, 64, (g, S) => {
      const grad = g.createLinearGradient(0, 0, 0, S);
      grad.addColorStop(0, "#fbbf24");
      grad.addColorStop(0.55, "#f97316");
      grad.addColorStop(1, "#dc2626");
      g.fillStyle = grad;
      g.fillRect(0, 0, S, S);
      g.fillStyle = "#22c55e";
      g.fillRect(0, 0, S, 10);
    }, false);
    textures.crystal = createCanvasTexture(gl, 64, (g, S) => {
      const grad = g.createLinearGradient(0, 0, S, S);
      grad.addColorStop(0, "#f472b6");
      grad.addColorStop(0.5, "#c026d3");
      grad.addColorStop(1, "#6d28d9");
      g.fillStyle = grad;
      g.fillRect(0, 0, S, S);
      g.fillStyle = "rgba(255,255,255,0.45)";
      g.fillRect(8, 8, 12, 48);
    }, false);
    textures.aku = createCanvasTexture(gl, 64, (g, S) => {
      g.fillStyle = "#92400e";
      g.fillRect(0, 0, S, S);
      g.fillStyle = "#ef4444"; g.fillRect(4, 2, 12, 14);
      g.fillStyle = "#22c55e"; g.fillRect(19, 2, 12, 14);
      g.fillStyle = "#eab308"; g.fillRect(34, 2, 12, 14);
      g.fillStyle = "#38bdf8"; g.fillRect(49, 2, 11, 14);
      g.fillStyle = "#bef264";
      g.fillRect(10, 24, 14, 12); g.fillRect(40, 24, 14, 12);
      g.fillStyle = "#fde047";
      g.fillRect(14, 44, 36, 12);
    });
    textures.enemy = createCanvasTexture(gl, 64, (g, S) => {
      g.fillStyle = "#4c1d95";
      g.fillRect(0, 0, S, S);
      g.fillStyle = "#a855f7";
      g.fillRect(6, 6, S - 12, S - 12);
      g.fillStyle = "#fde047";
      g.fillRect(12, 16, 12, 10); g.fillRect(40, 16, 12, 10);
      g.fillStyle = "#f43f5e";
      g.fillRect(16, 38, 32, 8);
    });
    textures.warp = createCanvasTexture(gl, 64, (g, S) => {
      g.fillStyle = "#0f172a";
      g.fillRect(0, 0, S, S);
      g.strokeStyle = "#38bdf8"; g.lineWidth = 4;
      g.strokeRect(4, 4, S - 8, S - 8);
      g.strokeStyle = "#ff7a00"; g.lineWidth = 4;
      g.strokeRect(14, 14, S - 28, S - 28);
      g.fillStyle = "#a855f7";
      g.fillRect(22, 22, 20, 20);
    });
    textures.medieval = createCanvasTexture(gl, 64, (g, S) => {
      g.fillStyle = "#3f6212";
      g.fillRect(0, 0, S, S);
      g.fillStyle = "#4d7c0f";
      g.fillRect(0, 0, 32, 32); g.fillRect(32, 32, 32, 32);
      g.fillStyle = "#57534e";
      g.fillRect(18, 0, 28, 64);
      g.fillStyle = "#78716c";
      g.fillRect(20, 4, 24, 12); g.fillRect(20, 22, 24, 12); g.fillRect(20, 40, 24, 12);
    }, true, true);
    textures.warpFloor = createCanvasTexture(gl, 64, (g, S) => {
      g.fillStyle = "#1e1b4b";
      g.fillRect(0, 0, S, S);
      g.fillStyle = "#312e81";
      g.fillRect(0, 0, 32, 32); g.fillRect(32, 32, 32, 32);
      g.strokeStyle = "#f59e0b";
      g.lineWidth = 2;
      g.strokeRect(1, 1, S - 2, S - 2);
    }, true, true);
    textures.egypt = createCanvasTexture(gl, 64, (g, S) => {
      g.fillStyle = "#b45309";
      g.fillRect(0, 0, S, S);
      g.fillStyle = "#d97706";
      g.fillRect(0, 0, 32, 32); g.fillRect(32, 32, 32, 32);
      g.fillStyle = "#78350f";
      g.fillRect(0, 30, S, 3); g.fillRect(30, 0, 3, S);
    }, true, true);
    textures.particle = createCanvasTexture(gl, 16, (g) => {
      g.fillStyle = "#ffffff";
      g.fillRect(0, 0, 16, 16);
    });
    return textures;
  }

  function createUnitCubeMesh(gl) {
    // 24 verts (4 per face), normals & UVs
    const P = [
      // +Z
      -0.5,-0.5,0.5, 0,0,1, 0,1,  0.5,-0.5,0.5, 0,0,1, 1,1,  0.5,0.5,0.5, 0,0,1, 1,0,  -0.5,0.5,0.5, 0,0,1, 0,0,
      // -Z
      0.5,-0.5,-0.5, 0,0,-1, 0,1, -0.5,-0.5,-0.5, 0,0,-1, 1,1, -0.5,0.5,-0.5, 0,0,-1, 1,0, 0.5,0.5,-0.5, 0,0,-1, 0,0,
      // +Y
      -0.5,0.5,0.5, 0,1,0, 0,1,  0.5,0.5,0.5, 0,1,0, 1,1,  0.5,0.5,-0.5, 0,1,0, 1,0,  -0.5,0.5,-0.5, 0,1,0, 0,0,
      // -Y
      -0.5,-0.5,-0.5, 0,-1,0, 0,1, 0.5,-0.5,-0.5, 0,-1,0, 1,1, 0.5,-0.5,0.5, 0,-1,0, 1,0, -0.5,-0.5,0.5, 0,-1,0, 0,0,
      // +X
      0.5,-0.5,0.5, 1,0,0, 0,1,  0.5,-0.5,-0.5, 1,0,0, 1,1,  0.5,0.5,-0.5, 1,0,0, 1,0,  0.5,0.5,0.5, 1,0,0, 0,0,
      // -X
      -0.5,-0.5,-0.5, -1,0,0, 0,1, -0.5,-0.5,0.5, -1,0,0, 1,1, -0.5,0.5,0.5, -1,0,0, 1,0, -0.5,0.5,-0.5, -1,0,0, 0,0,
    ];
    const I = [];
    for (let f = 0; f < 6; f++) {
      const b = f * 4;
      I.push(b, b + 1, b + 2, b, b + 2, b + 3);
    }
    const vbo = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(P), gl.STATIC_DRAW);
    const ibo = gl.createBuffer();
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ibo);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(I), gl.STATIC_DRAW);
    return { vbo, ibo, count: I.length };
  }

  function createCrystalMesh(gl) {
    // Double pyramid octahedron
    const verts = [];
    const top = [0, 0.75, 0], bot = [0, -0.75, 0];
    const ring = [[0, 0, 0.42], [0.42, 0, 0], [0, 0, -0.42], [-0.42, 0, 0]];
    const idx = [];
    let vi = 0;
    const pushTri = (a, b, c) => {
      const e1 = [b[0]-a[0], b[1]-a[1], b[2]-a[2]];
      const e2 = [c[0]-a[0], c[1]-a[1], c[2]-a[2]];
      const nx = e1[1]*e2[2] - e1[2]*e2[1], ny = e1[2]*e2[0] - e1[0]*e2[2], nz = e1[0]*e2[1] - e1[1]*e2[0];
      const nl = Math.hypot(nx, ny, nz) || 1;
      verts.push(a[0],a[1],a[2], nx/nl,ny/nl,nz/nl, 0.5,0);
      verts.push(b[0],b[1],b[2], nx/nl,ny/nl,nz/nl, 0,1);
      verts.push(c[0],c[1],c[2], nx/nl,ny/nl,nz/nl, 1,1);
      idx.push(vi, vi+1, vi+2);
      vi += 3;
    };
    for (let i = 0; i < 4; i++) {
      const p = ring[i], q = ring[(i + 1) & 3];
      pushTri(top, p, q);
      pushTri(bot, q, p);
    }
    const vbo = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(verts), gl.STATIC_DRAW);
    const ibo = gl.createBuffer();
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ibo);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(idx), gl.STATIC_DRAW);
    return { vbo, ibo, count: idx.length };
  }

  async function loadCrashPlayableAsset(gl) {
    const [binResp, img] = await Promise.all([
      fetch("web/assets/models/crash3_playable.bin"),
      new Promise((resolve, reject) => {
        const im = new Image();
        im.onload = () => resolve(im);
        im.onerror = () => reject(new Error("Falha ao carregar crash3_atlas.png"));
        im.src = "web/assets/models/crash3_atlas.png";
      }),
    ]);
    if (!binResp.ok) throw new Error(`HTTP ${binResp.status} em crash3_playable.bin`);
    const ab = await binResp.arrayBuffer();
    const dv = new DataView(ab);
    const magic = String.fromCharCode(dv.getUint8(0), dv.getUint8(1), dv.getUint8(2), dv.getUint8(3));
    if (magic !== "CR3M") throw new Error("Assinatura CR3M inválida");

    const vcount = dv.getUint16(6, true);
    const icount = dv.getUint16(8, true);
    const nframes = dv.getUint16(10, true);
    const nclips = dv.getUint16(12, true);
    const posScale = dv.getFloat32(16, true);

    let off = 24;
    const clips = {};
    const names = ["idle", "run", "spin", "jump"];
    for (let i = 0; i < nclips; i++) {
      clips[names[i] || `clip${i}`] = {
        start: dv.getUint16(off, true),
        count: dv.getUint16(off + 2, true),
        fps: dv.getFloat32(off + 4, true),
      };
      off += 8;
    }

    const indices = new Uint16Array(ab.slice(off, off + icount * 2));
    off += icount * 2;
    const uvU16 = new Uint16Array(ab.slice(off, off + vcount * 4));
    off += vcount * 4;
    const uvs = new Float32Array(vcount * 2);
    for (let i = 0; i < uvs.length; i++) uvs[i] = uvU16[i] / 65535.0;

    const frameVbos = [];
    const nrmScratch = new Float32Array(vcount * 3);
    for (let fi = 0; fi < nframes; fi++) {
      const fI16 = new Int16Array(ab.slice(off, off + vcount * 6));
      off += vcount * 6;
      nrmScratch.fill(0);
      for (let t = 0; t < icount; t += 3) {
        const i0 = indices[t], i1 = indices[t + 1], i2 = indices[t + 2];
        const x0 = fI16[i0 * 3] * posScale, y0 = fI16[i0 * 3 + 1] * posScale, z0 = fI16[i0 * 3 + 2] * posScale;
        const x1 = fI16[i1 * 3] * posScale, y1 = fI16[i1 * 3 + 1] * posScale, z1 = fI16[i1 * 3 + 2] * posScale;
        const x2 = fI16[i2 * 3] * posScale, y2 = fI16[i2 * 3 + 1] * posScale, z2 = fI16[i2 * 3 + 2] * posScale;
        const e1x = x1 - x0, e1y = y1 - y0, e1z = z1 - z0;
        const e2x = x2 - x0, e2y = y2 - y0, e2z = z2 - z0;
        const nx = e1y * e2z - e1z * e2y;
        const ny = e1z * e2x - e1x * e2z;
        const nz = e1x * e2y - e1y * e2x;
        nrmScratch[i0 * 3] += nx; nrmScratch[i0 * 3 + 1] += ny; nrmScratch[i0 * 3 + 2] += nz;
        nrmScratch[i1 * 3] += nx; nrmScratch[i1 * 3 + 1] += ny; nrmScratch[i1 * 3 + 2] += nz;
        nrmScratch[i2 * 3] += nx; nrmScratch[i2 * 3 + 1] += ny; nrmScratch[i2 * 3 + 2] += nz;
      }
      const packed = new Float32Array(vcount * 6);
      for (let v = 0; v < vcount; v++) {
        packed[v * 6] = fI16[v * 3] * posScale;
        packed[v * 6 + 1] = fI16[v * 3 + 1] * posScale;
        packed[v * 6 + 2] = fI16[v * 3 + 2] * posScale;
        let nx = nrmScratch[v * 3], ny = nrmScratch[v * 3 + 1], nz = nrmScratch[v * 3 + 2];
        const nl = Math.hypot(nx, ny, nz) || 1;
        packed[v * 6 + 3] = nx / nl;
        packed[v * 6 + 4] = ny / nl;
        packed[v * 6 + 5] = nz / nl;
      }
      const vbo = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
      gl.bufferData(gl.ARRAY_BUFFER, packed, gl.STATIC_DRAW);
      frameVbos.push(vbo);
    }

    const uvVbo = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, uvVbo);
    gl.bufferData(gl.ARRAY_BUFFER, uvs, gl.STATIC_DRAW);

    const ibo = gl.createBuffer();
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ibo);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, indices, gl.STATIC_DRAW);

    const atlasTex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, atlasTex);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, 0);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);

    return { vcount, icount, nframes, clips, frameVbos, uvVbo, ibo, atlasTex };
  }

  function buildEraLevel(eraIdx) {
    const crates = [];
    const wumpas = [];
    const enemies = [];
    const platforms = [];
    let nextId = 1;
    const addCrate = (kind, x, y, z) => {
      crates.push({ id: nextId++, kind, x, y, z, s: 1.0, alive: true, armed: false, fuse: 0, bounceAnim: 0 });
    };
    const addWumpa = (x, y, z) => {
      wumpas.push({ x, y, z, alive: true, phase: (x + z) * 0.7 });
    };
    const addEnemy = (x, y, z, span, speed) => {
      enemies.push({ cx: x, x, y, z, span, speed, dir: 1, alive: true, phase: z * 0.4 });
    };

    const zStart = 0;
    let zEnd = -132;
    if (eraIdx === 0) {
      // Era 1: Toad Village
      platforms.push({ x: 0, y: -0.25, z: -20, w: 9.0, h: 0.5, d: 50 });
      platforms.push({ x: 0, y: 0.15, z: -56, w: 7.4, h: 0.5, d: 14 });
      platforms.push({ x: 0, y: -0.25, z: -98, w: 9.0, h: 0.5, d: 64 });
      // Crate rows & stacks
      addCrate("wood", -2.2, 0.5, -10); addCrate("wood", -1.1, 0.5, -10); addCrate("wood", -1.65, 1.5, -10);
      addCrate("aku", 2.0, 0.5, -15);
      addCrate("bounce", 0, 0.5, -24);
      addCrate("tnt", -2.0, 0.5, -31); addCrate("wood", -0.9, 0.5, -31); addCrate("wood", -3.1, 0.5, -31);
      addCrate("wood", 1.8, 0.9, -56); addCrate("nitro", -2.2, 0.9, -56);
      addCrate("tnt", 0, 0.5, -78); addCrate("wood", 1.1, 0.5, -78); addCrate("wood", -1.1, 0.5, -78);
      addCrate("bounce", 2.4, 0.5, -94); addCrate("wood", 2.4, 1.5, -94);
      addCrate("nitro", -2.5, 0.5, -104); addCrate("wood", 0, 0.5, -108); addCrate("wood", 1.1, 0.5, -108);
      // Wumpa arcs
      for (let i = 0; i < 6; i++) addWumpa(0, 0.75, -6 - i * 2.2);
      for (let i = 0; i < 5; i++) addWumpa(-1.2 + i * 0.6, 1.8 + Math.sin(i * 0.7) * 0.7, -45 - i * 1.1);
      for (let i = 0; i < 5; i++) addWumpa(0, 1.1, -67 - i * 1.5);
      for (let i = 0; i < 5; i++) addWumpa(-1.8 + i * 0.9, 0.85, -86);
      // Enemies
      addEnemy(0, 0.55, -21, 2.7, 2.5);
      addEnemy(0, 0.55, -72, 3.0, 3.1);
      addEnemy(0, 0.55, -100, 2.8, 3.4);
    } else if (eraIdx === 1) {
      // Era 2: Time Twister Hub
      platforms.push({ x: 0, y: -0.25, z: -18, w: 9.2, h: 0.5, d: 44 });
      platforms.push({ x: -1.2, y: 0.35, z: -50, w: 5.5, h: 0.5, d: 12 });
      platforms.push({ x: 1.2, y: 0.85, z: -66, w: 5.5, h: 0.5, d: 12 });
      platforms.push({ x: 0, y: -0.25, z: -102, w: 9.2, h: 0.5, d: 56 });
      addCrate("aku", -2.5, 0.5, -9);
      addCrate("bounce", 0, 0.5, -16); addCrate("wood", 1.2, 0.5, -16); addCrate("wood", 1.2, 1.5, -16);
      addCrate("tnt", 0, 0.5, -28); addCrate("wood", -1.1, 0.5, -28); addCrate("wood", 1.1, 0.5, -28);
      addCrate("nitro", 0.9, 1.1, -50);
      addCrate("wood", 1.2, 1.6, -66); addCrate("bounce", -0.2, 1.6, -66);
      addCrate("tnt", -1.8, 0.5, -86); addCrate("nitro", 2.0, 0.5, -92);
      addCrate("wood", -0.6, 0.5, -106); addCrate("wood", 0.6, 0.5, -106); addCrate("wood", 0, 1.5, -106);
      for (let i = 0; i < 6; i++) addWumpa(Math.sin(i) * 1.4, 0.8, -5 - i * 2.2);
      for (let i = 0; i < 5; i++) addWumpa(-1.2, 1.35, -46 - i * 1.8);
      for (let i = 0; i < 5; i++) addWumpa(1.2, 1.85, -62 - i * 1.8);
      for (let i = 0; i < 6; i++) addWumpa(0, 0.85, -80 - i * 3.0);
      addEnemy(0, 0.55, -23, 3.0, 3.0);
      addEnemy(-1.2, 1.15, -51, 1.8, 2.2);
      addEnemy(0, 0.55, -97, 3.1, 3.8);
    } else {
      // Era 3: Tomb Time
      platforms.push({ x: 0, y: -0.25, z: -15, w: 8.6, h: 0.5, d: 38 });
      platforms.push({ x: 0, y: 0.45, z: -43, w: 6.2, h: 0.5, d: 11 });
      platforms.push({ x: 0, y: 0.95, z: -60, w: 6.2, h: 0.5, d: 11 });
      platforms.push({ x: 0, y: -0.25, z: -101, w: 9.0, h: 0.5, d: 62 });
      addCrate("wood", -1.5, 0.5, -8); addCrate("wood", 1.5, 0.5, -8);
      addCrate("aku", 0, 0.5, -13);
      addCrate("tnt", -1.6, 0.5, -24); addCrate("wood", -0.5, 0.5, -24); addCrate("nitro", 2.2, 0.5, -24);
      addCrate("bounce", 0, 1.2, -43); addCrate("wood", 1.5, 1.2, -43);
      addCrate("tnt", -1.2, 1.7, -60); addCrate("wood", 0, 1.7, -60); addCrate("wood", 1.2, 1.7, -60);
      addCrate("nitro", -2.2, 0.5, -84); addCrate("nitro", 2.2, 0.5, -84);
      addCrate("bounce", 0, 0.5, -94); addCrate("wood", 0, 1.5, -94);
      addCrate("tnt", 0, 0.5, -108); addCrate("wood", -1.1, 0.5, -108); addCrate("wood", 1.1, 0.5, -108);
      for (let i = 0; i < 6; i++) addWumpa(0, 0.8, -5 - i * 2.0);
      for (let i = 0; i < 5; i++) addWumpa(Math.cos(i) * 1.5, 0.85, -76 - i * 2.8);
      addEnemy(0, 0.55, -19, 2.8, 3.4);
      addEnemy(0, 1.75, -60, 2.0, 2.5);
      addEnemy(0, 0.55, -89, 3.0, 4.0);
      addEnemy(0, 0.55, -103, 3.2, 4.2);
    }

    const totalCrates = crates.filter((c) => c.kind !== "nitro").length;
    const crystal = { x: 0, y: 1.35, z: -118, collected: false };
    const portal = { x: 0, y: 1.55, z: -127 };
    return {
      eraIdx,
      platforms,
      crates,
      wumpas,
      enemies,
      crystal,
      portal,
      totalCrates,
      zStart,
      zEnd,
    };
  }

  // Controller State
  let mounted = false;
  let running = false;
  let musicEnabled = false;
  let curEraIdx = 0;
  let canvas = null;
  let gl = null;
  let crashProg = null;
  let worldProg = null;
  let crashMesh = null;
  let cubeMesh = null;
  let crystalMesh = null;
  let textures = null;
  let level = null;
  let rafId = 0;
  let lastTimeMs = 0;

  let ui = {};
  const keys = new Set();
  const touchInput = { moveX: 0, moveZ: 0, jumpPressed: false, spinPressed: false };

  const player = {
    x: 0, y: 0.05, z: 0,
    vx: 0, vy: 0, vz: 0,
    yaw: Math.PI,
    grounded: true,
    coyote: 0,
    jumpBuf: 0,
    jumpsLeft: 2,
    spinTimer: 0,
    spinCooldown: 0,
    spinAngle: 0,
    invuln: 0,
    aku: 0,
    lives: 4,
    wumpas: 0,
    brokenCrates: 0,
    elapsed: 0,
    status: "ready", // ready | playing | won | gameover
    lastSafeX: 0,
    lastSafeY: 0.2,
    lastSafeZ: 0,
    clip: "idle",
    animTime: 0,
  };

  const particles = [];
  let prevPadJump = false;
  let prevPadSpin = false;

  function playSfx(ename, vol = 0.75) {
    if (window.PSXMediaEngine && typeof window.PSXMediaEngine.playAdioSfxByName === "function") {
      window.PSXMediaEngine.playAdioSfxByName(ename, vol).catch(() => {});
    }
  }

  function spawnParticles(x, y, z, texKey, count = 10, speed = 5.5) {
    for (let i = 0; i < count; i++) {
      const a = Math.random() * Math.PI * 2;
      const sp = (0.3 + Math.random() * 0.7) * speed;
      particles.push({
        x, y, z,
        vx: Math.cos(a) * sp,
        vy: 2.5 + Math.random() * 5.0,
        vz: Math.sin(a) * sp,
        s: 0.16 + Math.random() * 0.14,
        life: 0.45 + Math.random() * 0.35,
        texKey,
      });
    }
  }

  function addWumpaCount(n) {
    player.wumpas += n;
    while (player.wumpas >= 50) {
      player.wumpas -= 50;
      player.lives += 1;
      playSfx("1up0A", 0.9);
    }
  }

  function hurtPlayer() {
    if (player.invuln > 0 || player.status !== "playing") return;
    if (player.aku > 0) {
      player.aku -= 1;
      player.invuln = 1.6;
      playSfx("ld00A", 0.85);
      spawnParticles(player.x, player.y + 1.0, player.z, "aku", 10, 4.5);
      return;
    }
    player.lives -= 1;
    playSfx("fal0A", 0.9);
    if (player.lives <= 0) {
      player.status = "gameover";
      showEndBanner("GAME OVER!", "O Crash perdeu todas as vidas. Clique em Reiniciar (ou tecla R) para tentar novamente!");
    } else {
      player.x = player.lastSafeX;
      player.y = player.lastSafeY + 1.2;
      player.z = player.lastSafeZ;
      player.vx = player.vy = player.vz = 0;
      player.invuln = 1.6;
    }
  }

  function destroyCrate(c, fromExplosion = false) {
    if (!c.alive) return;
    c.alive = false;
    if (c.kind === "nitro") {
      playSfx("tnt0A", 0.95);
      spawnParticles(c.x, c.y, c.z, "nitro", 18, 8.0);
      if (!fromExplosion && Math.hypot(player.x - c.x, player.y + 0.6 - c.y, player.z - c.z) < 2.6) {
        hurtPlayer();
      }
      return;
    }
    if (c.kind === "tnt") {
      playSfx("tnt0A", 0.95);
      spawnParticles(c.x, c.y, c.z, "tnt", 18, 8.0);
      if (!fromExplosion && Math.hypot(player.x - c.x, player.y + 0.6 - c.y, player.z - c.z) < 2.6) {
        hurtPlayer();
      }
      for (const other of level.crates) {
        if (other.alive && other.id !== c.id && Math.hypot(other.x - c.x, other.y - c.y, other.z - c.z) < 2.75) {
          destroyCrate(other, true);
        }
      }
      player.brokenCrates += 1;
      return;
    }
    player.brokenCrates += 1;
    if (c.kind === "aku") {
      player.aku = Math.min(2, player.aku + 1);
      playSfx("1up0A", 0.85);
      spawnParticles(c.x, c.y, c.z, "aku", 14, 5.5);
    } else if (c.kind === "bounce") {
      addWumpaCount(5);
      playSfx("bnc0A", 0.82);
      spawnParticles(c.x, c.y, c.z, "bounce", 12, 6.0);
    } else {
      addWumpaCount(2);
      playSfx("brk0A", 0.82);
      spawnParticles(c.x, c.y, c.z, "wood", 10, 5.5);
    }
  }

  function armTntCrate(c) {
    if (!c.alive || c.armed) return;
    c.armed = true;
    c.fuse = 2.1;
    playSfx("bap0A", 0.78);
  }

  function showEndBanner(title, sub) {
    if (!ui.overlay) return;
    ui.overlay.style.display = "flex";
    if (ui.overlayTitle) ui.overlayTitle.textContent = title;
    if (ui.overlayDesc) ui.overlayDesc.textContent = sub;
    if (ui.startBtn) ui.startBtn.textContent = "Jogar Novamente";
  }

  function resetLevel(startImmediately = true) {
    level = buildEraLevel(curEraIdx);
    particles.length = 0;
    player.x = 0; player.y = 0.2; player.z = 0;
    player.vx = 0; player.vy = 0; player.vz = 0;
    player.yaw = Math.PI;
    player.grounded = true;
    player.coyote = 0;
    player.jumpBuf = 0;
    player.jumpsLeft = 2;
    player.spinTimer = 0;
    player.spinCooldown = 0;
    player.spinAngle = 0;
    player.invuln = 0;
    player.aku = 0;
    player.lives = 4;
    player.wumpas = 0;
    player.brokenCrates = 0;
    player.elapsed = 0;
    player.lastSafeX = 0; player.lastSafeY = 0.2; player.lastSafeZ = 0;
    player.clip = "idle";
    player.animTime = 0;
    player.status = startImmediately ? "playing" : "ready";
    if (ui.overlay) {
      ui.overlay.style.display = startImmediately ? "none" : "flex";
    }
    updateHud();
  }

  function updateHud() {
    if (!level) return;
    if (ui.hudWumpa) ui.hudWumpa.textContent = String(player.wumpas);
    if (ui.hudCrates) ui.hudCrates.textContent = `${player.brokenCrates}/${level.totalCrates}`;
    if (ui.hudLives) ui.hudLives.textContent = String(player.lives);
    if (ui.hudCrystal) ui.hudCrystal.textContent = level.crystal.collected ? "1/1" : "0/1";
    if (ui.hudAku) ui.hudAku.textContent = player.aku > 0 ? `Escudo x${player.aku}` : "Sem máscara";
    if (ui.hudTime) {
      const s = Math.floor(player.elapsed);
      ui.hudTime.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
    }
  }

  function sampleFloorHeight(x, z, y) {
    for (const p of level.platforms) {
      const halfW = p.w * 0.5;
      const halfD = p.d * 0.5;
      if (Math.abs(x - p.x) <= halfW && Math.abs(z - p.z) <= halfD) {
        const top = p.y + p.h * 0.5;
        if (y >= top - 0.6) return top;
      }
    }
    return -999;
  }

  function pollGamepad() {
    if (!navigator.getGamepads) return { mx: 0, mz: 0, jump: false, spin: false };
    const pads = navigator.getGamepads();
    for (let i = 0; i < pads.length; i++) {
      const gp = pads[i];
      if (!gp) continue;
      let mx = Math.abs(gp.axes[0] || 0) > 0.18 ? gp.axes[0] : 0;
      let mz = Math.abs(gp.axes[1] || 0) > 0.18 ? gp.axes[1] : 0;
      if (gp.buttons[14]?.pressed) mx = -1;
      if (gp.buttons[15]?.pressed) mx = 1;
      if (gp.buttons[12]?.pressed) mz = -1;
      if (gp.buttons[13]?.pressed) mz = 1;
      const nowJump = Boolean(gp.buttons[0]?.pressed);
      const nowSpin = Boolean(gp.buttons[2]?.pressed || gp.buttons[1]?.pressed);
      const trigJump = nowJump && !prevPadJump;
      const trigSpin = nowSpin && !prevPadSpin;
      prevPadJump = nowJump;
      prevPadSpin = nowSpin;
      return { mx, mz, jump: trigJump, spin: trigSpin };
    }
    return { mx: 0, mz: 0, jump: false, spin: false };
  }

  function triggerJump() {
    player.jumpBuf = 0.13;
  }

  function triggerSpin() {
    if (player.spinTimer <= 0 && player.spinCooldown <= 0 && player.status === "playing") {
      player.spinTimer = 0.36;
      player.spinCooldown = 0.12;
      playSfx("!sp0A", 0.85);
    }
  }

  function stepPhysics(dt) {
    if (player.status !== "playing") {
      player.animTime += dt;
      return;
    }
    player.elapsed += dt;
    if (player.invuln > 0) player.invuln = Math.max(0, player.invuln - dt);
    if (player.spinCooldown > 0) player.spinCooldown = Math.max(0, player.spinCooldown - dt);
    if (player.coyote > 0) player.coyote = Math.max(0, player.coyote - dt);
    if (player.jumpBuf > 0) player.jumpBuf = Math.max(0, player.jumpBuf - dt);

    const pad = pollGamepad();
    if (pad.jump || touchInput.jumpPressed) {
      triggerJump();
      touchInput.jumpPressed = false;
    }
    if (pad.spin || touchInput.spinPressed) {
      triggerSpin();
      touchInput.spinPressed = false;
    }

    let inX = touchInput.moveX + pad.mx;
    let inZ = touchInput.moveZ + pad.mz;
    if (keys.has("ArrowLeft") || keys.has("KeyA")) inX -= 1;
    if (keys.has("ArrowRight") || keys.has("KeyD")) inX += 1;
    if (keys.has("ArrowUp") || keys.has("KeyW")) inZ -= 1;
    if (keys.has("ArrowDown") || keys.has("KeyS")) inZ += 1;

    const inLen = Math.hypot(inX, inZ);
    if (inLen > 1) { inX /= inLen; inZ /= inLen; }

    const moveSpeed = 9.2;
    player.vx = inX * moveSpeed;
    player.vz = inZ * moveSpeed;
    if (inLen > 0.12) {
      const targetYaw = Math.atan2(inX, inZ);
      let diff = targetYaw - player.yaw;
      while (diff > Math.PI) diff -= Math.PI * 2;
      while (diff < -Math.PI) diff += Math.PI * 2;
      player.yaw += diff * Math.min(1, dt * 14);
    }

    // Jump / Double Jump
    if (player.jumpBuf > 0) {
      if (player.grounded || player.coyote > 0) {
        player.vy = 11.4;
        player.grounded = false;
        player.coyote = 0;
        player.jumpsLeft = 1;
        player.jumpBuf = 0;
        playSfx("jmp0A", 0.72);
      } else if (player.jumpsLeft > 0) {
        player.vy = 10.6;
        player.jumpsLeft = 0;
        player.jumpBuf = 0;
        playSfx("jmp0A", 0.65);
      }
    }

    // Gravity
    player.vy -= 27.5 * dt;
    player.x += player.vx * dt;
    player.y += player.vy * dt;
    player.z += player.vz * dt;
    player.x = Math.max(-5.2, Math.min(5.2, player.x));

    // Platform floor support
    let supportY = sampleFloorHeight(player.x, player.z, player.y);

    // Crate top collision & side collision
    for (const c of level.crates) {
      if (!c.alive) continue;
      if (c.bounceAnim > 0) c.bounceAnim = Math.max(0, c.bounceAnim - dt * 4);
      const dx = Math.abs(player.x - c.x);
      const dz = Math.abs(player.z - c.z);
      const cTop = c.y + c.s * 0.5;
      const cBot = c.y - c.s * 0.5;

      // Spinning destroys nearby crates!
      if (player.spinTimer > 0 && Math.hypot(player.x - c.x, player.y + 0.55 - c.y, player.z - c.z) < 1.55) {
        destroyCrate(c, false);
        continue;
      }

      if (dx < 0.78 && dz < 0.78) {
        if (player.vy <= 0 && player.y >= cTop - 0.35 && player.y <= cTop + 0.35) {
          if (c.kind === "nitro") {
            destroyCrate(c, false);
          } else if (c.kind === "tnt") {
            armTntCrate(c);
            player.y = cTop;
            player.vy = 9.8;
            player.jumpsLeft = 1;
          } else if (c.kind === "bounce") {
            c.bounceAnim = 1.0;
            addWumpaCount(1);
            playSfx("bnc0A", 0.78);
            player.y = cTop;
            player.vy = 14.2;
            player.jumpsLeft = 1;
          } else {
            destroyCrate(c, false);
            player.y = cTop;
            player.vy = 11.0;
            player.jumpsLeft = 1;
          }
        } else if (player.vy > 1.0 && player.y + 1.5 > cBot && player.y + 0.7 < cBot + 0.4) {
          if (c.kind === "nitro") {
            destroyCrate(c, false);
          } else if (c.kind === "tnt") {
            armTntCrate(c);
            player.vy = -2.0;
          } else {
            destroyCrate(c, false);
            player.vy = -1.5;
          }
        } else if (player.y + 1.3 > cBot + 0.1 && player.y < cTop - 0.15) {
          if (c.kind === "nitro") {
            destroyCrate(c, false);
          } else if (dx > dz) {
            player.x = c.x + (player.x > c.x ? 0.8 : -0.8);
          } else {
            player.z = c.z + (player.z > c.z ? 0.8 : -0.8);
          }
        }
      }
    }

    // Fuse countdown on armed TNTs
    for (const c of level.crates) {
      if (c.alive && c.armed) {
        c.fuse -= dt;
        if (c.fuse <= 0) {
          c.armed = false;
          destroyCrate(c, true);
          if (Math.hypot(player.x - c.x, player.y + 0.6 - c.y, player.z - c.z) < 2.8) {
            hurtPlayer();
          }
        }
      }
    }

    if (player.y <= supportY && player.vy <= 0 && supportY > -100) {
      if (!player.grounded && player.vy < -5) {
        playSfx("ld00A", 0.38);
      }
      player.y = supportY;
      player.vy = 0;
      player.grounded = true;
      player.coyote = 0.11;
      player.jumpsLeft = 2;
      player.lastSafeX = player.x;
      player.lastSafeY = supportY;
      player.lastSafeZ = player.z;
    } else {
      player.grounded = false;
    }

    // Fall into pit
    if (player.y < -4.5) {
      hurtPlayer();
    }

    // Collect Wumpas
    for (const w of level.wumpas) {
      if (!w.alive) continue;
      if (Math.hypot(player.x - w.x, player.y + 0.7 - w.y, player.z - w.z) < 1.15) {
        w.alive = false;
        addWumpaCount(1);
        playSfx("bap0A", 0.65);
        spawnParticles(w.x, w.y, w.z, "wumpa", 6, 3.8);
      }
    }

    // Enemies
    for (const en of level.enemies) {
      if (!en.alive) continue;
      en.x += en.dir * en.speed * dt;
      if (en.x > en.cx + en.span) { en.x = en.cx + en.span; en.dir = -1; }
      if (en.x < en.cx - en.span) { en.x = en.cx - en.span; en.dir = 1; }
      const d = Math.hypot(player.x - en.x, player.z - en.z);
      const dy = player.y - en.y;
      if (player.spinTimer > 0 && d < 1.65 && Math.abs(dy) < 1.3) {
        en.alive = false;
        playSfx("yip0A", 0.85);
        spawnParticles(en.x, en.y + 0.4, en.z, "enemy", 14, 6.5);
      } else if (d < 1.05 && dy > 0.25 && dy < 1.15 && player.vy < 0) {
        en.alive = false;
        player.vy = 11.5;
        playSfx("yip0A", 0.85);
        spawnParticles(en.x, en.y + 0.4, en.z, "enemy", 14, 6.5);
      } else if (d < 0.95 && Math.abs(dy) < 0.9) {
        hurtPlayer();
      }
    }

    // Collect Crystal
    if (!level.crystal.collected) {
      if (Math.hypot(player.x - level.crystal.x, player.y + 0.7 - level.crystal.y, player.z - level.crystal.z) < 1.45) {
        level.crystal.collected = true;
        playSfx("1up0A", 0.92);
        spawnParticles(level.crystal.x, level.crystal.y, level.crystal.z, "crystal", 18, 6.5);
      }
    }

    // Enter Warp Portal -> Win!
    if (Math.hypot(player.x - level.portal.x, player.z - level.portal.z) < 1.65 && Math.abs(player.y - 0.1) < 1.8) {
      player.status = "won";
      playSfx("WAp2A", 0.9);
      spawnParticles(player.x, player.y + 1.0, player.z, "warp", 22, 7.0);
      showEndBanner(
        `FASE CONCLUÍDA! (${ERAS[curEraIdx].name})`,
        `Wumpas: ${player.wumpas} · Caixas: ${player.brokenCrates}/${level.totalCrates} · Cristal: ${level.crystal.collected ? "Sim" : "Não"} · Tempo: ${player.elapsed.toFixed(1)}s`
      );
    }

    // Particles
    for (let i = particles.length - 1; i >= 0; i--) {
      const pt = particles[i];
      pt.life -= dt;
      if (pt.life <= 0) {
        particles.splice(i, 1);
        continue;
      }
      pt.vy -= 18 * dt;
      pt.x += pt.vx * dt;
      pt.y += pt.vy * dt;
      pt.z += pt.vz * dt;
    }

    // Choose Crash animation clip
    if (player.spinTimer > 0) {
      player.spinTimer = Math.max(0, player.spinTimer - dt);
      player.spinAngle += 28 * dt;
      player.clip = "spin";
    } else if (!player.grounded) {
      player.clip = "jump";
    } else if (Math.hypot(player.vx, player.vz) > 0.6) {
      player.clip = "run";
    } else {
      player.clip = "idle";
    }
    player.animTime += dt;
    updateHud();
  }

  function renderFrame() {
    if (!gl || !crashMesh || !level) return;
    const era = ERAS[curEraIdx];
    const w = canvas.width;
    const h = canvas.height;
    gl.viewport(0, 0, w, h);
    gl.clearColor(era.fogColor[0], era.fogColor[1], era.fogColor[2], 1.0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST);

    const proj = mat4Perspective(new Float32Array(16), (52 * Math.PI) / 180, w / Math.max(1, h), 0.25, 110.0);
    const camEye = [player.x * 0.55, Math.max(2.3, player.y + 3.2), player.z + 7.2];
    const camCenter = [player.x * 0.75, Math.max(0.8, player.y + 0.9), player.z - 2.6];
    const view = mat4LookAt(new Float32Array(16), camEye, camCenter, [0, 1, 0]);
    const vp = mat4Multiply(new Float32Array(16), proj, view);
    const model = new Float32Array(16);
    const mvp = new Float32Array(16);

    // 1. World & Objects Shader
    gl.useProgram(worldProg.prog);
    gl.enable(gl.CULL_FACE);
    gl.uniform3fv(worldProg.uFogColor, era.fogColor);
    gl.uniform3f(worldProg.uLightDir, 0.45, 0.85, 0.35);

    const bindWorldMesh = (mesh) => {
      gl.bindBuffer(gl.ARRAY_BUFFER, mesh.vbo);
      gl.vertexAttribPointer(worldProg.aPos, 3, gl.FLOAT, false, 32, 0);
      gl.enableVertexAttribArray(worldProg.aPos);
      gl.vertexAttribPointer(worldProg.aNrm, 3, gl.FLOAT, false, 32, 12);
      gl.enableVertexAttribArray(worldProg.aNrm);
      gl.vertexAttribPointer(worldProg.aUv, 2, gl.FLOAT, false, 32, 24);
      gl.enableVertexAttribArray(worldProg.aUv);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, mesh.ibo);
    };

    const drawWorldItem = (mesh, tex, x, y, z, yaw, sx, sy, sz, uvTileX = 1, uvTileY = 1, tint = [1, 1, 1]) => {
      mat4ModelTRS(model, x, y, z, yaw, sx, sy, sz);
      mat4Multiply(mvp, vp, model);
      gl.uniformMatrix4fv(worldProg.uMvp, false, mvp);
      gl.uniformMatrix4fv(worldProg.uModel, false, model);
      gl.uniform2f(worldProg.uUvScale, uvTileX, uvTileY);
      gl.uniform3fv(worldProg.uTint, tint);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.uniform1i(worldProg.uTex, 0);
      gl.drawElements(gl.TRIANGLES, mesh.count, gl.UNSIGNED_SHORT, 0);
    };

    bindWorldMesh(cubeMesh);
    const floorTex = textures[era.floorKind === "medieval" ? "medieval" : (era.floorKind === "warp" ? "warpFloor" : "egypt")];
    for (const p of level.platforms) {
      drawWorldItem(cubeMesh, floorTex, p.x, p.y, p.z, 0, p.w, p.h, p.d, p.w * 0.5, p.d * 0.5);
    }

    // Crates
    for (const c of level.crates) {
      if (!c.alive) continue;
      let tex = textures[c.kind] || textures.wood;
      let sy = c.s;
      if (c.bounceAnim > 0) {
        sy = c.s * (1.0 - Math.sin(c.bounceAnim * Math.PI) * 0.25);
      }
      if (c.kind === "tnt" && c.armed && Math.floor(c.fuse * 7) % 2 === 0) {
        tex = textures.tntFlash;
      }
      drawWorldItem(cubeMesh, tex, c.x, c.y, c.z, 0, c.s, sy, c.s);
    }

    // Enemies
    const tNow = player.elapsed;
    for (const en of level.enemies) {
      if (!en.alive) continue;
      drawWorldItem(cubeMesh, textures.enemy, en.x, en.y + Math.abs(Math.sin(tNow * 6 + en.phase)) * 0.14, en.z, en.dir > 0 ? 0.4 : -0.4, 0.95, 0.85, 0.95);
    }

    // Aku Aku shield hovering next to Crash
    if (player.aku > 0) {
      const ax = player.x + Math.cos(tNow * 3.5) * 0.9;
      const az = player.z + Math.sin(tNow * 3.5) * 0.9;
      const ay = player.y + 1.35 + Math.sin(tNow * 5) * 0.12;
      drawWorldItem(cubeMesh, textures.aku, ax, ay, az, tNow * 2.2, 0.42, 0.55, 0.18, 1, 1, player.aku > 1 ? [1.3, 1.15, 0.7] : [1, 1, 1]);
    }

    // Warp Portal Pillars + Center
    drawWorldItem(cubeMesh, textures.warp, level.portal.x - 1.5, 1.4, level.portal.z, 0, 0.45, 2.8, 0.45);
    drawWorldItem(cubeMesh, textures.warp, level.portal.x + 1.5, 1.4, level.portal.z, 0, 0.45, 2.8, 0.45);
    drawWorldItem(cubeMesh, textures.warp, level.portal.x, 1.45, level.portal.z, tNow * 1.8, 2.1, 2.1, 0.28, 1, 1, [1.1, 1.1, 1.2]);

    // Particles
    for (const pt of particles) {
      drawWorldItem(cubeMesh, textures[pt.texKey] || textures.particle, pt.x, pt.y, pt.z, pt.life * 6, pt.s, pt.s, pt.s);
    }

    // Wumpa fruits & Time Crystal (octahedron crystal mesh!)
    bindWorldMesh(crystalMesh);
    for (const wmp of level.wumpas) {
      if (!wmp.alive) continue;
      drawWorldItem(crystalMesh, textures.wumpa, wmp.x, wmp.y + Math.sin(tNow * 4 + wmp.phase) * 0.12, wmp.z, tNow * 2.6 + wmp.phase, 0.48, 0.48, 0.48);
    }
    if (!level.crystal.collected) {
      drawWorldItem(crystalMesh, textures.crystal, level.crystal.x, level.crystal.y + Math.sin(tNow * 3) * 0.18, level.crystal.z, tNow * 2.2, 1.0, 1.35, 1.0, 1, 1, [1.25, 1.1, 1.35]);
    }

    // 2. Render Real PS1 Crash 3 Morphing Mesh!
    if (!(player.invuln > 0 && Math.floor(player.invuln * 16) % 2 === 1)) {
      gl.useProgram(crashProg.prog);
      gl.disable(gl.CULL_FACE);

      const clip = crashMesh.clips[player.clip] || crashMesh.clips.idle;
      const fFloat = (player.animTime * clip.fps) % clip.count;
      const f0 = Math.floor(fFloat);
      const f1 = (f0 + 1) % clip.count;
      const frac = fFloat - f0;

      gl.bindBuffer(gl.ARRAY_BUFFER, crashMesh.frameVbos[clip.start + f0]);
      gl.vertexAttribPointer(crashProg.aPosA, 3, gl.FLOAT, false, 24, 0);
      gl.enableVertexAttribArray(crashProg.aPosA);
      gl.vertexAttribPointer(crashProg.aNrmA, 3, gl.FLOAT, false, 24, 12);
      gl.enableVertexAttribArray(crashProg.aNrmA);

      gl.bindBuffer(gl.ARRAY_BUFFER, crashMesh.frameVbos[clip.start + f1]);
      gl.vertexAttribPointer(crashProg.aPosB, 3, gl.FLOAT, false, 24, 0);
      gl.enableVertexAttribArray(crashProg.aPosB);
      gl.vertexAttribPointer(crashProg.aNrmB, 3, gl.FLOAT, false, 24, 12);
      gl.enableVertexAttribArray(crashProg.aNrmB);

      gl.bindBuffer(gl.ARRAY_BUFFER, crashMesh.uvVbo);
      gl.vertexAttribPointer(crashProg.aUv, 2, gl.FLOAT, false, 8, 0);
      gl.enableVertexAttribArray(crashProg.aUv);

      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, crashMesh.ibo);

      const renderYaw = player.spinTimer > 0 ? player.yaw + player.spinAngle : player.yaw;
      mat4ModelTRS(model, player.x, player.y, player.z, renderYaw, 0.92, 0.92, 0.92);
      mat4Multiply(mvp, vp, model);

      gl.uniformMatrix4fv(crashProg.uMvp, false, mvp);
      gl.uniformMatrix4fv(crashProg.uModel, false, model);
      gl.uniform1f(crashProg.uMorph, frac);
      gl.uniform3fv(crashProg.uFogColor, era.fogColor);
      gl.uniform3f(crashProg.uLightDir, 0.45, 0.85, 0.35);

      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, crashMesh.atlasTex);
      gl.uniform1i(crashProg.uTex, 0);

      gl.drawElements(gl.TRIANGLES, crashMesh.icount, gl.UNSIGNED_SHORT, 0);
    }
  }

  function loop(nowMs) {
    if (!running) return;
    const dt = Math.min(0.05, Math.max(0.001, (nowMs - (lastTimeMs || nowMs)) * 0.001));
    lastTimeMs = nowMs;
    stepPhysics(dt);
    renderFrame();
    rafId = requestAnimationFrame(loop);
  }

  function initShaders() {
    const crashVs = `
      attribute vec3 aPosA, aNrmA, aPosB, aNrmB;
      attribute vec2 aUv;
      uniform mat4 uMvp, uModel;
      uniform float uMorph;
      varying vec2 vUv;
      varying vec3 vNrm;
      varying float vDepth;
      void main() {
        vec3 p = mix(aPosA, aPosB, uMorph);
        vec3 n = normalize(mix(aNrmA, aNrmB, uMorph));
        vec4 clipPos = uMvp * vec4(p, 1.0);
        gl_Position = clipPos;
        vUv = aUv;
        vNrm = normalize((uModel * vec4(n, 0.0)).xyz);
        vDepth = clipPos.w;
      }
    `;
    const crashFs = `
      precision mediump float;
      varying vec2 vUv;
      varying vec3 vNrm;
      varying float vDepth;
      uniform sampler2D uTex;
      uniform vec3 uLightDir, uFogColor;
      void main() {
        vec4 tex = texture2D(uTex, vUv);
        if (tex.a < 0.15) discard;
        float diff = max(dot(normalize(vNrm), normalize(uLightDir)), 0.0) * 0.65 + 0.45;
        vec3 col = tex.rgb * diff;
        float fog = clamp((vDepth - 35.0) / 70.0, 0.0, 0.85);
        gl_FragColor = vec4(mix(col, uFogColor, fog), 1.0);
      }
    `;
    const cProg = createProgram(gl, crashVs, crashFs);
    crashProg = {
      prog: cProg,
      aPosA: gl.getAttribLocation(cProg, "aPosA"),
      aNrmA: gl.getAttribLocation(cProg, "aNrmA"),
      aPosB: gl.getAttribLocation(cProg, "aPosB"),
      aNrmB: gl.getAttribLocation(cProg, "aNrmB"),
      aUv: gl.getAttribLocation(cProg, "aUv"),
      uMvp: gl.getUniformLocation(cProg, "uMvp"),
      uModel: gl.getUniformLocation(cProg, "uModel"),
      uMorph: gl.getUniformLocation(cProg, "uMorph"),
      uTex: gl.getUniformLocation(cProg, "uTex"),
      uLightDir: gl.getUniformLocation(cProg, "uLightDir"),
      uFogColor: gl.getUniformLocation(cProg, "uFogColor"),
    };

    const worldVs = `
      attribute vec3 aPos, aNrm;
      attribute vec2 aUv;
      uniform mat4 uMvp, uModel;
      uniform vec2 uUvScale;
      varying vec2 vUv;
      varying vec3 vNrm;
      varying float vDepth;
      void main() {
        vec4 clipPos = uMvp * vec4(aPos, 1.0);
        gl_Position = clipPos;
        vUv = aUv * uUvScale;
        vNrm = normalize((uModel * vec4(aNrm, 0.0)).xyz);
        vDepth = clipPos.w;
      }
    `;
    const worldFs = `
      precision mediump float;
      varying vec2 vUv;
      varying vec3 vNrm;
      varying float vDepth;
      uniform sampler2D uTex;
      uniform vec3 uLightDir, uFogColor, uTint;
      void main() {
        vec4 tex = texture2D(uTex, vUv);
        float diff = max(dot(normalize(vNrm), normalize(uLightDir)), 0.0) * 0.6 + 0.48;
        vec3 col = tex.rgb * uTint * diff;
        float fog = clamp((vDepth - 35.0) / 70.0, 0.0, 0.85);
        gl_FragColor = vec4(mix(col, uFogColor, fog), 1.0);
      }
    `;
    const wProg = createProgram(gl, worldVs, worldFs);
    worldProg = {
      prog: wProg,
      aPos: gl.getAttribLocation(wProg, "aPos"),
      aNrm: gl.getAttribLocation(wProg, "aNrm"),
      aUv: gl.getAttribLocation(wProg, "aUv"),
      uMvp: gl.getUniformLocation(wProg, "uMvp"),
      uModel: gl.getUniformLocation(wProg, "uModel"),
      uUvScale: gl.getUniformLocation(wProg, "uUvScale"),
      uTex: gl.getUniformLocation(wProg, "uTex"),
      uLightDir: gl.getUniformLocation(wProg, "uLightDir"),
      uFogColor: gl.getUniformLocation(wProg, "uFogColor"),
      uTint: gl.getUniformLocation(wProg, "uTint"),
    };
  }

  function bindTouchControls() {
    if (ui.joyZone) {
      let activeId = null;
      const updateJoy = (cx, cy) => {
        const r = ui.joyZone.getBoundingClientRect();
        const midX = r.left + r.width * 0.5;
        const midY = r.top + r.height * 0.5;
        const maxR = Math.max(16, r.width * 0.36);
        let dx = (cx - midX) / maxR;
        let dy = (cy - midY) / maxR;
        const len = Math.hypot(dx, dy);
        if (len > 1) { dx /= len; dy /= len; }
        touchInput.moveX = dx;
        touchInput.moveZ = dy;
        if (ui.joyKnob) {
          ui.joyKnob.style.transform = `translate(${dx * maxR}px, ${dy * maxR}px)`;
        }
      };
      const resetJoy = () => {
        activeId = null;
        touchInput.moveX = 0;
        touchInput.moveZ = 0;
        if (ui.joyKnob) ui.joyKnob.style.transform = "translate(0px, 0px)";
      };
      ui.joyZone.addEventListener("pointerdown", (e) => {
        e.preventDefault();
        activeId = e.pointerId;
        ui.joyZone.setPointerCapture(e.pointerId);
        updateJoy(e.clientX, e.clientY);
      });
      ui.joyZone.addEventListener("pointermove", (e) => {
        if (e.pointerId === activeId) updateJoy(e.clientX, e.clientY);
      });
      ui.joyZone.addEventListener("pointerup", (e) => { if (e.pointerId === activeId) resetJoy(); });
      ui.joyZone.addEventListener("pointercancel", resetJoy);
    }

    if (ui.touchJump) {
      ui.touchJump.addEventListener("pointerdown", (e) => {
        e.preventDefault();
        touchInput.jumpPressed = true;
      });
    }
    if (ui.touchSpin) {
      ui.touchSpin.addEventListener("pointerdown", (e) => {
        e.preventDefault();
        touchInput.spinPressed = true;
      });
    }
  }

  async function mount(elements) {
    ui = elements || {};
    canvas = ui.canvas || document.getElementById("crash3GameCanvas");
    if (!canvas || mounted) return;

    const onKeyDown = (e) => {
      if (player.status !== "playing") return;
      if (["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Space"].includes(e.code)) {
        const tag = (document.activeElement && document.activeElement.tagName) || "";
        if (tag !== "INPUT" && tag !== "SELECT" && tag !== "TEXTAREA") e.preventDefault();
      }
      if (!keys.has(e.code)) {
        if (e.code === "Space" || e.code === "KeyZ" || e.code === "KeyJ") triggerJump();
        if (e.code === "KeyX" || e.code === "ShiftLeft" || e.code === "ShiftRight" || e.code === "KeyK") triggerSpin();
        if (e.code === "KeyR") restart();
      }
      keys.add(e.code);
    };
    const onKeyUp = (e) => keys.delete(e.code);
    window.addEventListener("keydown", onKeyDown, { passive: false });
    window.addEventListener("keyup", onKeyUp);
    bindTouchControls();

    gl = canvas.getContext("webgl", { alpha: false, antialias: true })
      || canvas.getContext("experimental-webgl", { alpha: false, antialias: true });
    if (!gl) {
      if (ui.overlayDesc) ui.overlayDesc.textContent = "WebGL 1.0 indisponível neste navegador.";
      return;
    }

    initShaders();
    textures = buildProceduralTextures(gl);
    cubeMesh = createUnitCubeMesh(gl);
    crystalMesh = createCrystalMesh(gl);
    crashMesh = await loadCrashPlayableAsset(gl);

    mounted = true;
    resetLevel(false);
    renderFrame();
  }

  function start() {
    if (!mounted) return;
    if (player.status === "won" || player.status === "gameover") {
      resetLevel(true);
    } else {
      player.status = "playing";
      if (ui.overlay) ui.overlay.style.display = "none";
    }
    if (musicEnabled && window.PSXMediaEngine) {
      window.PSXMediaEngine.startBackgroundMidiByEname(ERAS[curEraIdx].song).catch(() => {});
    }
    resume();
  }

  function pause() {
    running = false;
    if (rafId) {
      cancelAnimationFrame(rafId);
      rafId = 0;
    }
    keys.clear();
  }

  function resume() {
    if (!mounted) return;
    if (!running) {
      running = true;
      lastTimeMs = performance.now();
      rafId = requestAnimationFrame(loop);
    }
  }

  function restart() {
    resetLevel(true);
    resume();
  }

  function setEra(idx) {
    curEraIdx = Math.max(0, Math.min(ERAS.length - 1, Number(idx) || 0));
    const wasPlaying = player.status === "playing";
    resetLevel(wasPlaying);
    renderFrame();
    if (wasPlaying && musicEnabled && window.PSXMediaEngine) {
      window.PSXMediaEngine.startBackgroundMidiByEname(ERAS[curEraIdx].song).catch(() => {});
    }
  }

  function toggleMusic() {
    musicEnabled = !musicEnabled;
    if (window.PSXMediaEngine) {
      if (musicEnabled) {
        window.PSXMediaEngine.startBackgroundMidiByEname(ERAS[curEraIdx].song).catch(() => {});
      } else {
        window.PSXMediaEngine.stopBackgroundMidi();
      }
    }
    return musicEnabled;
  }

  window.Crash3WebGLGame = {
    ERAS,
    mount,
    start,
    pause,
    resume,
    restart,
    setEra,
    toggleMusic,
    isMusicEnabled: () => musicEnabled,
    getStats: () => ({
      mounted,
      running,
      status: player.status,
      era: ERAS[curEraIdx].id,
      clip: player.clip,
      x: Number(player.x.toFixed(2)),
      y: Number(player.y.toFixed(2)),
      z: Number(player.z.toFixed(2)),
      wumpas: player.wumpas,
      brokenCrates: player.brokenCrates,
      totalCrates: level ? level.totalCrates : 0,
      lives: player.lives,
      aku: player.aku,
      crystal: level ? level.crystal.collected : false,
      nframes: crashMesh ? crashMesh.nframes : 0,
    }),
  };
})();
