"use strict";

/* Atlas Cosmos (Titanium & Stardust Edition) — World Labs Atlas inspired 3D spatial
   point-cloud manifold, micro-stardust bokeh, whisper-thin silver/champagne filaments,
   and Apple Pro specular surface lighting. Pure visual backdrop; honors reduced motion. */
(() => {
  const canvas = document.getElementById("atlas-cosmos");
  if (!canvas || typeof canvas.getContext !== "function") return;
  const ctx = canvas.getContext("2d", { alpha: true });
  if (!ctx) return;

  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

  // Restrained cinema-grade palette: Alabaster Pearl, Champagne Dust, Glacial Ice, Titanium Mist
  const PALETTE = [
    { r: 245, g: 245, b: 247 }, // Pure Alabaster Starlight
    { r: 232, g: 211, b: 176 }, // Warm Champagne Gold Dust
    { r: 196, g: 219, b: 248 }, // Glacial Silver-Ice
    { r: 245, g: 245, b: 247 }, // Starlight (higher weight)
    { r: 168, g: 175, b: 190 }  // Brushed Titanium Mist
  ];

  let width = 0;
  let height = 0;
  let dpr = 1;
  let nodes = [];
  let terrain = [];
  let rafId = 0;
  let running = false;

  const pointer = {
    x: 0.5,
    y: 0.44,
    tx: 0.5,
    ty: 0.44,
    px: -9999,
    py: -9999,
    active: false
  };
  let pulseEnergy = 0;
  let time = 0;

  function createScene() {
    const mobile = width < 760;
    const count = mobile ? 92 : 186;
    nodes = [];

    for (let i = 0; i < count; i += 1) {
      // Sculpted 3D orbital band + deep-field dust (World Labs spatial reconstruction feel)
      const band = i < count * 0.68;
      const angle = (i / count) * Math.PI * 2 * 3.0 + Math.random() * 0.45;
      const radial = band
        ? 0.34 + Math.pow(Math.random(), 0.85) * 0.72
        : 0.15 + Math.random() * 1.05;
      const x = Math.cos(angle) * radial;
      const z = Math.sin(angle) * radial;
      const y = band
        ? Math.sin(angle * 1.5) * 0.18 + (Math.random() - 0.5) * 0.38
        : (Math.random() - 0.5) * 0.92;

      const color = PALETTE[i % PALETTE.length];
      const isAnchor = i % 13 === 0; // Sparse, delicate optical bokeh anchors
      nodes.push({
        x,
        y,
        z,
        vx: (Math.random() - 0.5) * 0.00022,
        vy: (Math.random() - 0.5) * 0.00018,
        vz: (Math.random() - 0.5) * 0.00022,
        size: isAnchor ? 1.65 + Math.random() * 1.15 : 0.52 + Math.random() * 1.05,
        anchor: isAnchor,
        phase: Math.random() * Math.PI * 2,
        speed: 0.45 + Math.random() * 0.85,
        color
      });
    }

    // Subtle 3D spatial elevation point-grid along lower horizon
    terrain = [];
    const cols = mobile ? 20 : 38;
    const rows = mobile ? 7 : 12;
    for (let r = 0; r < rows; r += 1) {
      for (let c = 0; c < cols; c += 1) {
        terrain.push({
          u: (c / (cols - 1)) * 2 - 1,
          v: r / (rows - 1),
          phase: c * 0.24 + r * 0.38
        });
      }
    }
  }

  function resize() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    width = Math.max(window.innerWidth || 1, 1);
    height = Math.max(window.innerHeight || 1, 1);
    canvas.width = Math.floor(width * dpr);
    canvas.height = Math.floor(height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    createScene();
    if (reducedMotion.matches) renderFrame(0);
  }

  function renderFrame(dt) {
    time += dt * 0.001;
    pulseEnergy *= 0.945;

    pointer.x += (pointer.tx - pointer.x) * 0.045;
    pointer.y += (pointer.ty - pointer.y) * 0.045;

    ctx.clearRect(0, 0, width, height);

    const cx = width * 0.55;
    const cy = height * 0.43;
    const scale = Math.max(width, height) * 0.66;
    const fov = 1.72;

    const yaw = time * 0.038 + (pointer.x - 0.5) * 0.28;
    const pitch = 0.14 + Math.sin(time * 0.03) * 0.05 + (pointer.y - 0.5) * 0.18;
    const cosY = Math.cos(yaw);
    const sinY = Math.sin(yaw);
    const cosP = Math.cos(pitch);
    const sinP = Math.sin(pitch);

    // 1. Spatial horizon point-mesh (subtle architectural depth floor)
    const floorY = height * 0.8;
    for (let i = 0; i < terrain.length; i += 1) {
      const d = terrain[i];
      const depth = 0.42 + d.v * 1.45;
      const undulation = Math.sin(time * 0.85 + d.phase) * (6 + pulseEnergy * 10);
      const sx = cx + (d.u * width * 0.74) / depth + (pointer.x - 0.5) * -28 * (1 / depth);
      const sy = floorY + (d.v * height * 0.24) / (depth * 0.74) + undulation * (1 - d.v * 0.6);
      if (sx < -10 || sx > width + 10 || sy < -10 || sy > height + 10) continue;
      const edgeFade = 1 - Math.abs(d.u) * 0.65;
      const alpha = (1 - d.v) * edgeFade * 0.14;
      if (alpha <= 0.01) continue;
      ctx.fillStyle = `rgba(220, 226, 238, ${alpha.toFixed(3)})`;
      ctx.beginPath();
      ctx.arc(sx, sy, Math.max(0.55, 1.2 / depth), 0, Math.PI * 2);
      ctx.fill();
    }

    // 2. Project 3D micro-stardust manifold
    const projected = [];
    for (let i = 0; i < nodes.length; i += 1) {
      const n = nodes[i];
      if (!reducedMotion.matches) {
        n.x += n.vx;
        n.y += n.vy;
        n.z += n.vz;
        if (n.x > 1.2 || n.x < -1.2) n.vx *= -1;
        if (n.y > 0.88 || n.y < -0.88) n.vy *= -1;
        if (n.z > 1.2 || n.z < -1.2) n.vz *= -1;
      }

      const expand = 1 + pulseEnergy * 0.055 + Math.sin(time * n.speed + n.phase) * 0.018;
      const rx = (n.x * cosY - n.z * sinY) * expand;
      const rz1 = (n.x * sinY + n.z * cosY) * expand;
      const ry = n.y * expand * cosP - rz1 * sinP;
      const rz = n.y * expand * sinP + rz1 * cosP;

      const perspective = fov / (fov + rz + 1.12);
      if (perspective <= 0.12) continue;

      const sx = cx + rx * scale * perspective;
      const sy = cy + ry * scale * perspective;
      if (sx < -50 || sx > width + 50 || sy < -50 || sy > height + 50) continue;

      let cursorBoost = 0;
      if (pointer.active) {
        const dx = sx - pointer.px;
        const dy = sy - pointer.py;
        const distSq = dx * dx + dy * dy;
        if (distSq < 40000) {
          cursorBoost = (1 - Math.sqrt(distSq) / 200) * 0.45;
        }
      }

      const shimmer = 0.72 + 0.28 * Math.sin(time * 1.35 * n.speed + n.phase);
      const alpha = Math.min(0.88, (0.12 + perspective * 0.44) * shimmer + cursorBoost + pulseEnergy * 0.14);
      projected.push({
        sx,
        sy,
        rz,
        r: n.size * perspective * (1 + cursorBoost * 0.35),
        alpha,
        anchor: n.anchor,
        color: n.color,
        cursorBoost
      });
    }

    projected.sort((a, b) => b.rz - a.rz);

    // 3. Whisper-thin constellation filaments
    const linkDist = width < 760 ? 88 : 122;
    const linkDistSq = linkDist * linkDist;
    ctx.lineWidth = 0.5;
    for (let i = 0; i < projected.length; i += 1) {
      const a = projected[i];
      let links = 0;
      for (let j = i + 1; j < projected.length && links < 2; j += 1) {
        const b = projected[j];
        const dx = a.sx - b.sx;
        const dy = a.sy - b.sy;
        const dSq = dx * dx + dy * dy;
        if (dSq < linkDistSq && Math.abs(a.rz - b.rz) < 0.38) {
          const proximity = 1 - Math.sqrt(dSq) / linkDist;
          const lineAlpha = proximity * 0.095 * Math.min(a.alpha, b.alpha) + Math.min(a.cursorBoost, b.cursorBoost) * 0.12;
          if (lineAlpha > 0.012) {
            ctx.strokeStyle = `rgba(${a.color.r}, ${a.color.g}, ${a.color.b}, ${lineAlpha.toFixed(3)})`;
            ctx.beginPath();
            ctx.moveTo(a.sx, a.sy);
            ctx.lineTo(b.sx, b.sy);
            ctx.stroke();
            links += 1;
          }
        }
      }
    }

    // 4. Render delicate optical bokeh & crisp pinpoint stardust
    for (let i = 0; i < projected.length; i += 1) {
      const p = projected[i];
      const { r, g, b } = p.color;

      if (p.anchor || p.cursorBoost > 0.14) {
        const halo = p.r * (p.anchor ? 5.2 : 3.8);
        const grad = ctx.createRadialGradient(p.sx, p.sy, 0, p.sx, p.sy, halo);
        grad.addColorStop(0, `rgba(${r}, ${g}, ${b}, ${(p.alpha * 0.3).toFixed(3)})`);
        grad.addColorStop(0.45, `rgba(${r}, ${g}, ${b}, ${(p.alpha * 0.08).toFixed(3)})`);
        grad.addColorStop(1, `rgba(${r}, ${g}, ${b}, 0)`);
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.arc(p.sx, p.sy, halo, 0, Math.PI * 2);
        ctx.fill();
      }

      ctx.fillStyle = `rgba(${r}, ${g}, ${b}, ${p.alpha.toFixed(3)})`;
      ctx.beginPath();
      ctx.arc(p.sx, p.sy, Math.max(0.48, p.r), 0, Math.PI * 2);
      ctx.fill();
    }
  }

  let lastTs = 0;
  function loop(ts) {
    if (!running) return;
    const dt = lastTs ? Math.min(48, ts - lastTs) : 16;
    lastTs = ts;
    renderFrame(dt);
    rafId = window.requestAnimationFrame(loop);
  }

  function start() {
    if (reducedMotion.matches || document.hidden || running) return;
    running = true;
    lastTs = 0;
    rafId = window.requestAnimationFrame(loop);
  }

  function stop() {
    running = false;
    if (rafId) {
      window.cancelAnimationFrame(rafId);
      rafId = 0;
    }
  }

  let rafPointer = 0;
  window.addEventListener("pointermove", event => {
    pointer.px = event.clientX;
    pointer.py = event.clientY;
    pointer.tx = width ? event.clientX / width : 0.5;
    pointer.ty = height ? event.clientY / height : 0.5;
    pointer.active = true;

    if (!rafPointer && !reducedMotion.matches) {
      rafPointer = window.requestAnimationFrame(() => {
        rafPointer = 0;
        const card = event.target && typeof event.target.closest === "function"
          ? event.target.closest(".panel, .companion-card, .research-tools, .project-card, .topic-card, .case-card, .benchmark-task-card, .dual-axis-card, .lemma-mini-card")
          : null;
        if (card) {
          const rect = card.getBoundingClientRect();
          card.style.setProperty("--spot-x", `${(event.clientX - rect.left).toFixed(1)}px`);
          card.style.setProperty("--spot-y", `${(event.clientY - rect.top).toFixed(1)}px`);
        }
      });
    }
  }, { passive: true });

  window.addEventListener("pointerleave", () => {
    pointer.active = false;
    pointer.tx = 0.5;
    pointer.ty = 0.44;
  }, { passive: true });

  document.addEventListener("yanzheng:stage", () => { pulseEnergy = Math.min(1, pulseEnergy + 0.6); });
  document.addEventListener("click", event => {
    if (event.target && typeof event.target.closest === "function" &&
        event.target.closest(".nav-item, .button-primary, .sample-chip")) {
      pulseEnergy = Math.min(1, pulseEnergy + 0.35);
    }
  }, { passive: true });

  window.addEventListener("resize", resize, { passive: true });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) stop();
    else start();
  });
  if (typeof reducedMotion.addEventListener === "function") {
    reducedMotion.addEventListener("change", () => {
      if (reducedMotion.matches) {
        stop();
        renderFrame(0);
      } else {
        start();
      }
    });
  }

  resize();
  start();
})();
