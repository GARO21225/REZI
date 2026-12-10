export interface Utilisateur { id: number; email: string; prenom: string; nom: string; role: string }
export interface Organisation { id: number; nom: string; type: string; ville?: string; mon_role?: string }
export interface Media {
  id: number; type: string; url: string; titre?: string; piece?: string; ordre: number;
  liens?: { vers: number; yaw: number; pitch: number; texte?: string | null }[] | null;
}
export interface Bien {
  id: number; reference: string; titre: string; description?: string; type_bien: string; categorie: string;
  mode: string; statut: string; luxe: boolean; organisation_id?: number;
  prix_vente?: number; loyer_mensuel?: number; prix_nuit?: number; devise: string;
  surface_terrain_m2?: number; surface_batie_m2?: number; nb_pieces?: number; nb_chambres?: number; nb_salles_eau?: number;
  equipements?: string[]; adresse?: string; ville?: string; commune?: string; quartier?: string;
  latitude?: number; longitude?: number; visite_360_url?: string; modele_3d_url?: string; video_url?: string;
  medias: Media[]; peut_modifier: boolean; distance_km?: number;
}
export interface Opportunite {
  id: number; client_id: number; titre: string; etape: string; montant_estime?: number; montant_final?: number;
  commission?: number; devise: string; probabilite?: number; bien_id?: number; agent_id?: number;
}
export interface Client { id: number; nom?: string; prenom?: string; raison_sociale?: string; email?: string; telephone?: string; types: string[]; source?: string }
export interface EtapeTx {
  id: number; ordre: number; code: string; libelle: string; validateur: string; statut: string;
  documents_requis: string[]; facultative: boolean; je_peux_valider: boolean; commentaire?: string; validee_le?: string;
}
export interface Dossier {
  id: number; reference: string; statut: string; montant?: number; devise: string; progression_pct: number;
  mes_roles: string[]; bien?: { id: number; reference: string; titre: string };
  etapes: EtapeTx[]; participants: { id: number; role: string; nom: string }[];
  documents: { id: number; type: string; nom: string; roles_autorises: string[] }[];
  taches: { id: number; titre: string; statut: string; role_assigne?: string }[];
}

export const prixPrincipal = (b: Bien) =>
  b.mode === "location" ? b.loyer_mensuel : b.mode === "location_saisonniere" ? b.prix_nuit : b.prix_vente;
export const LIBELLES_MODE: Record<string, string> = {
  vente: "Vente", location: "Location", location_saisonniere: "Séjour", vente_location: "Vente / location",
};
export const LIBELLES_STATUT: Record<string, string> = {
  brouillon: "Brouillon", disponible: "Disponible", sous_mandat: "Sous mandat", sous_offre: "Sous offre",
  en_transaction: "En transaction", vendu: "Vendu", loue: "Loué", indisponible: "Indisponible",
};
