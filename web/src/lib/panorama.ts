/**
 * Géométrie d'une photo panoramique pour la visite 360°.
 *
 * - Image 2:1 (caméra 360°, « Photo Sphere ») : sphère complète, 360° × 180°.
 * - Panorama de téléphone (bande large, ex. 8000 × 1500) : il ne couvre qu'une partie de la
 *   sphère. On considère un champ vertical d'environ 70° (téléphone tenu en hauteur), d'où
 *   l'angle horizontal = rapport largeur/hauteur × 70°, plafonné à 360° (tour complet).
 *   Le regard est limité à la zone photographiée : ni étirement, ni zone vide.
 */
export interface GeometriePanorama {
  complet: boolean;
  haov: number;   // angle horizontal couvert (degrés)
  vaov: number;   // angle vertical couvert (degrés)
  minYaw?: number; maxYaw?: number; minPitch: number; maxPitch: number;
}

const CHAMP_VERTICAL_TELEPHONE = 70;

export function geometriePanorama(largeur: number, hauteur: number): GeometriePanorama {
  const r = largeur / hauteur;
  if (r >= 1.9 && r <= 2.1) return { complet: true, haov: 360, vaov: 180, minPitch: -90, maxPitch: 90 };
  let vaov = CHAMP_VERTICAL_TELEPHONE;
  let haov = r * vaov;
  if (haov >= 360) { haov = 360; vaov = 360 / r; }        // tour complet : le vertical découle des proportions
  vaov = Math.min(vaov, 180);
  const g: GeometriePanorama = { complet: false, haov: Math.round(haov), vaov: Math.round(vaov),
    minPitch: -vaov / 2, maxPitch: vaov / 2 };
  if (haov < 360) { g.minYaw = -haov / 2; g.maxYaw = haov / 2; }
  return g;
}

/** Réduit l'image si elle dépasse ce que la carte graphique peut afficher (souvent 4096 px sur téléphone). */
export function dimensionsAffichables(largeur: number, hauteur: number, max: number) {
  const k = Math.min(1, max / largeur, max / hauteur);
  return { largeur: Math.round(largeur * k), hauteur: Math.round(hauteur * k), reduite: k < 1 };
}

/**
 * Champ de vision horizontal maximal (degrés) pour que la hauteur visible ne dépasse pas
 * la bande photographiée (sinon on voit du noir au-dessus et au-dessous).
 * `proportion` = largeur / hauteur de la fenêtre d'affichage (petite sur un téléphone tenu droit).
 */
export function champMaximal(g: GeometriePanorama, proportion: number): number {
  if (g.complet) return 120;
  const rad = Math.PI / 180;
  const vertical = g.vaov * 0.95;
  const horizontal = 2 * Math.atan(Math.tan((vertical / 2) * rad) * proportion) / rad;
  return Math.max(20, Math.min(120, horizontal));
}
