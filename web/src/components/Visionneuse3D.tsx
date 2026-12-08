import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

/** Affiche un modèle GLB/glTF FOURNI (relevé, maquette). Aucun modèle n'est généré. */
export default function Visionneuse3D({ url, fond = "#f1f5f9" }: { url: string; fond?: string }) {
  const conteneur = useRef<HTMLDivElement>(null);
  const [etat, setEtat] = useState<"chargement" | "pret" | "erreur">("chargement");

  useEffect(() => {
    const el = conteneur.current;
    if (!el) return;
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(fond);
    const camera = new THREE.PerspectiveCamera(45, el.clientWidth / el.clientHeight, 0.1, 5000);
    const rendu = new THREE.WebGLRenderer({ antialias: true });
    rendu.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    rendu.setSize(el.clientWidth, el.clientHeight);
    el.appendChild(rendu.domElement);
    scene.add(new THREE.HemisphereLight(0xffffff, 0x444444, 2.5));
    const soleil = new THREE.DirectionalLight(0xffffff, 2);
    soleil.position.set(5, 10, 7);
    scene.add(soleil);
    const controles = new OrbitControls(camera, rendu.domElement);
    controles.enableDamping = true;
    let anim = 0;
    new GLTFLoader().load(url, (gltf) => {
      const modele = gltf.scene;
      const boite = new THREE.Box3().setFromObject(modele);
      const taille = boite.getSize(new THREE.Vector3()).length() || 1;
      const centre = boite.getCenter(new THREE.Vector3());
      modele.position.sub(centre);
      scene.add(modele);
      camera.position.set(taille * 0.8, taille * 0.5, taille * 0.8);
      camera.lookAt(0, 0, 0);
      setEtat("pret");
    }, undefined, () => setEtat("erreur"));
    const boucle = () => { controles.update(); rendu.render(scene, camera); anim = requestAnimationFrame(boucle); };
    boucle();
    const redim = () => { camera.aspect = el.clientWidth / el.clientHeight; camera.updateProjectionMatrix(); rendu.setSize(el.clientWidth, el.clientHeight); };
    window.addEventListener("resize", redim);
    return () => { cancelAnimationFrame(anim); window.removeEventListener("resize", redim); controles.dispose(); rendu.dispose(); el.removeChild(rendu.domElement); };
  }, [url, fond]);

  return (
    <div className="relative h-full min-h-72 w-full overflow-hidden rounded-2xl" ref={conteneur}>
      {etat !== "pret" && <p className="absolute inset-0 grid place-items-center text-sm text-slate-500">{etat === "erreur" ? "Modèle 3D indisponible" : "Chargement du modèle 3D…"}</p>}
    </div>
  );
}
