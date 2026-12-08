// Client de l'API REZI. Le jeton reste dans sessionStorage (fermé avec l'onglet) et n'est
// jamais placé dans une URL. Toute réponse 401 ferme la session.
const CLE = "rezi_pro_jeton";

export class ErreurApi extends Error {
  constructor(public statut: number, message: string) {
    super(message);
  }
}

export const session = {
  jeton: () => sessionStorage.getItem(CLE),
  ouvrir: (j: string) => sessionStorage.setItem(CLE, j),
  fermer: () => sessionStorage.removeItem(CLE),
};

function messageErreur(corps: unknown, statut: number): string {
  const d = (corps as { detail?: unknown })?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d) && d[0]?.msg) return String(d[0].msg).replace(/^Value error, /, "");
  return statut >= 500 ? "Le service est momentanément indisponible" : `Erreur ${statut}`;
}

export async function api<T = unknown>(chemin: string, options: RequestInit & { json?: unknown } = {}): Promise<T> {
  const entetes = new Headers(options.headers);
  const jeton = session.jeton();
  if (jeton) entetes.set("Authorization", `Bearer ${jeton}`);
  let corps = options.body;
  if (options.json !== undefined) {
    entetes.set("Content-Type", "application/json");
    corps = JSON.stringify(options.json);
  }
  const r = await fetch(`/api${chemin}`, { ...options, headers: entetes, body: corps });
  if (r.status === 401 && jeton) {
    session.fermer();
    window.dispatchEvent(new Event("rezi:deconnexion"));
  }
  const texte = await r.text();
  const donnees = texte ? JSON.parse(texte) : null;
  if (!r.ok) throw new ErreurApi(r.status, messageErreur(donnees, r.status));
  return donnees as T;
}

export const montant = (v: number | null | undefined, devise = "XOF") =>
  v == null ? "—" : new Intl.NumberFormat("fr-FR", { maximumFractionDigits: devise === "XOF" ? 0 : 2 }).format(v) +
    " " + (({ XOF: "FCFA", EUR: "€", USD: "$" } as Record<string, string>)[devise] ?? devise);

export const dateFr = (iso?: string | null) =>
  iso ? new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" }) : "—";
