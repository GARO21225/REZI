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

export async function api<T = unknown>(chemin: string, options: RequestInit & { json?: unknown; cle?: string } = {}): Promise<T> {
  const entetes = new Headers(options.headers);
  if (options.cle) entetes.set("Idempotency-Key", options.cle);   // création sans doublon (voir useEnvoi)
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

/** Ouvre un document HTML protégé (ex. quittance) dans un nouvel onglet : le jeton part en en-tête, jamais dans l'URL. */
export async function ouvrirDocument(chemin: string) {
  const onglet = window.open("", "_blank");
  const r = await fetch(`/api${chemin}`, { headers: { Authorization: `Bearer ${session.jeton() ?? ""}` } });
  const texte = await r.text();
  if (!r.ok) {
    onglet?.close();
    let message = `Erreur ${r.status}`;
    try { message = JSON.parse(texte).detail ?? message; } catch { /* réponse non JSON */ }
    throw new ErreurApi(r.status, message);
  }
  const url = URL.createObjectURL(new Blob([texte], { type: "text/html" }));
  if (onglet) onglet.location.href = url; else window.location.href = url;
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
