"use client";

import React, { useMemo, useRef } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { ContactShadows, Environment, Float, RoundedBox } from "@react-three/drei";
import * as THREE from "three";

interface StudioCinemaStageProps {
  reducedMotion: boolean;
}

function StudioMonitorRig({ reducedMotion }: { reducedMotion: boolean }) {
  const rigRef = useRef<THREE.Group>(null);
  const wheelRef = useRef<THREE.Mesh>(null);
  const mobileFrameRef = useRef<THREE.Group>(null);
  const scanBarRef = useRef<THREE.Mesh>(null);

  const screenTexture = useMemo(() => {
    const canvas = document.createElement("canvas");
    canvas.width = 1024;
    canvas.height = 576;
    const ctx = canvas.getContext("2d");
    if (ctx) {
      ctx.fillStyle = "#080b14";
      ctx.fillRect(0, 0, 1024, 576);

      // Subtle cinema studio backlight gradient on monitor surface
      const grad = ctx.createRadialGradient(512, 250, 40, 512, 270, 520);
      grad.addColorStop(0, "rgba(56, 189, 248, 0.22)");
      grad.addColorStop(0.55, "rgba(99, 102, 241, 0.14)");
      grad.addColorStop(1, "rgba(8, 11, 20, 1)");
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, 1024, 576);

      // Subject silhouette framing box (9:16 active extraction region)
      ctx.strokeStyle = "rgba(56, 189, 248, 0.85)";
      ctx.lineWidth = 3;
      ctx.strokeRect(362, 48, 300, 400);

      // Rule-of-thirds guides inside crop box
      ctx.strokeStyle = "rgba(148, 163, 184, 0.22)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(462, 48);
      ctx.lineTo(462, 448);
      ctx.moveTo(562, 48);
      ctx.lineTo(562, 448);
      ctx.moveTo(362, 181);
      ctx.lineTo(662, 181);
      ctx.moveTo(362, 315);
      ctx.lineTo(662, 315);
      ctx.stroke();

      // Calibrated waveform bars along bottom timeline strip
      ctx.fillStyle = "#0e1424";
      ctx.fillRect(36, 472, 952, 76);
      for (let i = 0; i < 64; i++) {
        const x = 52 + i * 14.5;
        const h = 14 + Math.abs(Math.sin(i * 0.45) * 32 + Math.cos(i * 0.9) * 14);
        ctx.fillStyle = i >= 22 && i <= 41 ? "#38bdf8" : "rgba(148, 163, 184, 0.4)";
        ctx.fillRect(x, 510 - h / 2, 8, h);
      }

      // Caption indicator pill inside vertical crop
      ctx.fillStyle = "rgba(9, 12, 21, 0.9)";
      ctx.fillRect(388, 372, 248, 44);
      ctx.strokeStyle = "rgba(99, 102, 241, 0.65)";
      ctx.strokeRect(388, 372, 248, 44);
      ctx.fillStyle = "#f8fafc";
      ctx.font = "bold 20px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("9:16 SUBJECT LOCK", 512, 401);

      // Timecode HUD
      ctx.fillStyle = "#94a3b8";
      ctx.font = "18px monospace";
      ctx.textAlign = "left";
      ctx.fillText("REC  00:14:22:08  •  24.00 FPS", 44, 40);
    }
    const tex = new THREE.CanvasTexture(canvas);
    tex.colorSpace = THREE.SRGBColorSpace;
    return tex;
  }, []);

  const verticalTexture = useMemo(() => {
    const canvas = document.createElement("canvas");
    canvas.width = 450;
    canvas.height = 800;
    const ctx = canvas.getContext("2d");
    if (ctx) {
      ctx.fillStyle = "#080b14";
      ctx.fillRect(0, 0, 450, 800);
      const grad = ctx.createLinearGradient(0, 0, 450, 800);
      grad.addColorStop(0, "rgba(99, 102, 241, 0.25)");
      grad.addColorStop(0.5, "rgba(15, 23, 42, 0.92)");
      grad.addColorStop(1, "rgba(56, 189, 248, 0.16)");
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, 450, 800);

      // Speaker framing silhouette
      ctx.fillStyle = "rgba(30, 41, 59, 0.85)";
      ctx.beginPath();
      ctx.arc(225, 260, 74, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillRect(125, 355, 200, 175);

      // Safe zone indicator
      ctx.strokeStyle = "rgba(148, 163, 184, 0.24)";
      ctx.setLineDash([8, 6]);
      ctx.strokeRect(28, 84, 394, 590);
      ctx.setLineDash([]);

      // Burned-in caption preview
      ctx.fillStyle = "#070910";
      ctx.fillRect(58, 560, 334, 62);
      ctx.fillStyle = "#ffffff";
      ctx.font = "bold 24px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("FRAME LOCKED", 225, 598);
      ctx.fillStyle = "#38bdf8";
      ctx.fillRect(58, 616, 210, 4);
    }
    const tex = new THREE.CanvasTexture(canvas);
    tex.colorSpace = THREE.SRGBColorSpace;
    return tex;
  }, []);

  useFrame((state) => {
    if (reducedMotion) return;
    const t = state.clock.getElapsedTime();
    if (rigRef.current) {
      rigRef.current.rotation.y = THREE.MathUtils.lerp(
        rigRef.current.rotation.y,
        state.pointer.x * 0.14 - 0.08,
        0.05
      );
      rigRef.current.rotation.x = THREE.MathUtils.lerp(
        rigRef.current.rotation.x,
        -state.pointer.y * 0.07 + 0.05,
        0.05
      );
    }
    if (wheelRef.current) {
      wheelRef.current.rotation.y = t * 0.25 + state.pointer.x * 0.5;
    }
    if (mobileFrameRef.current) {
      mobileFrameRef.current.position.y = 0.05 + Math.sin(t * 1.4) * 0.04;
    }
    if (scanBarRef.current) {
      scanBarRef.current.position.x = -0.55 + ((t * 0.28) % 1.1);
    }
  });

  return (
    <group ref={rigRef} position={[0, 0.15, 0]}>
      {/* Main 16:9 Cinema Monitor Chassis */}
      <group position={[-0.45, 0.25, -0.1]}>
        <RoundedBox args={[3.1, 1.84, 0.14]} radius={0.04} smoothness={4} castShadow receiveShadow>
          <meshStandardMaterial color="#141925" metalness={0.72} roughness={0.32} />
        </RoundedBox>
        {/* Brushed aluminum inner bezel */}
        <RoundedBox args={[2.96, 1.7, 0.02]} position={[0, 0, 0.072]} radius={0.02} smoothness={4}>
          <meshStandardMaterial color="#1f2738" metalness={0.82} roughness={0.28} />
        </RoundedBox>
        {/* Screen plane */}
        <mesh position={[0, 0, 0.085]}>
          <planeGeometry args={[2.84, 1.58]} />
          <meshStandardMaterial
            map={screenTexture}
            emissive="#ffffff"
            emissiveMap={screenTexture}
            emissiveIntensity={0.62}
            roughness={0.18}
            metalness={0.05}
          />
        </mesh>
        {/* Active timeline playhead */}
        <mesh ref={scanBarRef} position={[0, -0.55, 0.092]}>
          <boxGeometry args={[0.015, 0.26, 0.01]} />
          <meshStandardMaterial color="#38bdf8" emissive="#38bdf8" emissiveIntensity={1.6} />
        </mesh>
        {/* Monitor Neck & Base Stand */}
        <mesh position={[0, -1.16, -0.02]} castShadow>
          <boxGeometry args={[0.24, 0.52, 0.12]} />
          <meshStandardMaterial color="#1c2230" metalness={0.85} roughness={0.26} />
        </mesh>
        <RoundedBox args={[1.15, 0.06, 0.65]} position={[0, -1.42, 0.12]} radius={0.02} castShadow receiveShadow>
          <meshStandardMaterial color="#151a26" metalness={0.8} roughness={0.3} />
        </RoundedBox>
      </group>

      {/* Articulated 9:16 Vertical Short-Form Output Slate */}
      <Float speed={reducedMotion ? 0 : 1.4} rotationIntensity={0.05} floatIntensity={0.15}>
        <group ref={mobileFrameRef} position={[1.45, 0.05, 0.45]} rotation={[0, -0.28, 0]}>
          <RoundedBox args={[1.05, 1.84, 0.09]} radius={0.06} smoothness={4} castShadow receiveShadow>
            <meshStandardMaterial color="#161c2a" metalness={0.82} roughness={0.25} />
          </RoundedBox>
          <mesh position={[0, 0, 0.05]}>
            <planeGeometry args={[0.92, 1.68]} />
            <meshStandardMaterial
              map={verticalTexture}
              emissive="#ffffff"
              emissiveMap={verticalTexture}
              emissiveIntensity={0.58}
              roughness={0.16}
            />
          </mesh>
          {/* Indigo Status LED */}
          <mesh position={[0, 0.87, 0.048]}>
            <boxGeometry args={[0.16, 0.018, 0.01]} />
            <meshStandardMaterial color="#6366f1" emissive="#6366f1" emissiveIntensity={1.8} />
          </mesh>
        </group>
      </Float>

      {/* Foreground Tactile Editing Console + Rotary Jog Wheel */}
      <group position={[-0.3, -1.12, 0.85]} rotation={[0.18, 0, 0]}>
        <RoundedBox args={[1.85, 0.12, 0.62]} radius={0.03} smoothness={4} castShadow receiveShadow>
          <meshStandardMaterial color="#121722" metalness={0.68} roughness={0.36} />
        </RoundedBox>
        {/* Rotary Jog Dial */}
        <mesh ref={wheelRef} position={[-0.45, 0.09, 0.02]} castShadow>
          <cylinderGeometry args={[0.18, 0.2, 0.08, 36]} />
          <meshStandardMaterial color="#2a3347" metalness={0.9} roughness={0.22} />
        </mesh>
        {/* Keycaps / Transport Controls */}
        {[-0.02, 0.18, 0.38, 0.58].map((x, idx) => (
          <RoundedBox
            key={x}
            args={[0.13, 0.04, 0.13]}
            position={[x, 0.075, 0.06]}
            radius={0.01}
            castShadow
          >
            <meshStandardMaterial
              color={idx === 1 ? "#6366f1" : "#1f2738"}
              emissive={idx === 1 ? "#4f46e5" : "#000000"}
              emissiveIntensity={idx === 1 ? 0.65 : 0}
              metalness={0.45}
              roughness={0.4}
            />
          </RoundedBox>
        ))}
      </group>
    </group>
  );
}

export default function StudioCinemaStage({ reducedMotion }: StudioCinemaStageProps) {
  return (
    <Canvas
      shadows
      dpr={[1, 1.75]}
      frameloop={reducedMotion ? "demand" : "always"}
      camera={{ position: [0.35, 0.2, 4.7], fov: 38 }}
      gl={{ antialias: true, powerPreference: "high-performance", alpha: true }}
      className="h-full w-full"
    >
      <ambientLight intensity={0.42} />
      <directionalLight
        position={[4.5, 5.5, 4.0]}
        intensity={2.1}
        color="#f8fafc"
        castShadow
        shadow-mapSize-width={1024}
        shadow-mapSize-height={1024}
      />
      <pointLight position={[-3.5, 1.8, 2.2]} intensity={1.8} color="#6366f1" distance={9} />
      <pointLight position={[3.2, 1.2, -1.2]} intensity={1.6} color="#38bdf8" distance={8} />
      <Environment preset="city" />
      <StudioMonitorRig reducedMotion={reducedMotion} />
      <ContactShadows
        position={[0, -1.45, 0]}
        opacity={0.55}
        scale={8}
        blur={2.4}
        far={3}
        color="#020617"
      />
    </Canvas>
  );
}
