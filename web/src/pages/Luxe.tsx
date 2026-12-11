import { ArrowUpRight, X } from "lucide-react";
import { lazy, Suspense, useEffect, useState } from "react";
// Police de titrage de la vitrine (OFL-1.1), chargée seulement avec cette page
import "@fontsource/cormorant-garamond/latin-400.css";
import "@fontsource/cormorant-garamond/latin-500.css";
import { useParams } from "react-router-dom";
import { api, montant } from "../lib/api";
import { useApi } from "../lib/useApi";
import { prixPrincipal, LIBELLES_MODE, type Bien } from "../lib/types";
import CarteBiens from "../components/CarteBiens";

const Visite360 = lazy(() => import("../components/Visite360"));
const Visionneuse3D = lazy(() => import("../components/Visionneuse3D"));

interface Env { zones: { nom: string; type: string }[]; alertes: string[]; plus_proches: Record<string, { nom: string; distance_m: number }>; avertissement: string }
const CATEGORIES: Record<string, string> = { ecole: "École", sante: "Santé", commerce: "Commerces", marche: "Marché", transport: "Transport",
  lieu_culte: "Lieu de culte", banque: "Banque", loisirs: "Loisirs", administration: "Administration", securite: "Sécurité" };

/** REZI Luxury 360 : vitrine premium d'un bien, mêmes données et mêmes services que REZI. */
export function Luxe() {
  const { id } = useParams();
  const { donnees: b, erreur } = useApi<Bien>(`/biens/${id}`);
  const env = useApi<Env>(b?.latitude != null ? `/sig/biens/${id}/environnement?rayon_m=2000` : null);
  const [photo, setPhoto] = useState<string | null>(null);
  useEffect(() => {   // Échap ferme la photo agrandie
    if (!photo) return;
    const f = (e: KeyboardEvent) => e.key === "Escape" && setPhoto(null);
    window.addEventListener("keydown", f);
    return () => window.removeEventListener("keydown", f);
  }, [photo]);
  if (erreur) return <div className="grid min-h-screen place-items-center bg-nuit-900 text-or-400">Ce bien n'est pas disponible.</div>;
  if (!b) return <div className="min-h-screen bg-nuit-900" />;
  const photos = b.medias.filter((m) => m.type === "photo");
  const visites = b.medias.filter((m) => m.type === "visite_360");
  const scenes = visites.filter((m) => m.url.startsWith("/uploads/"));   // panoramas hébergés par REZI
  const visite = visites[0];
  const plans = b.medias.filter((m) => m.type === "plan");
  const modele3d = b.modele_3d_url || b.medias.find((m) => m.type === "modele_3d")?.url;
  const visiteExterne = scenes.length === 0 ? (visite?.url || b.visite_360_url) : null;
  // présentation des pièces : photos regroupées par pièce (« Salon », « Chambre 1 »…), sans pièce à la fin
  const pieces = Array.from(new Set(photos.map((p) => p.piece || ""))).sort((a, c) => (a === "") === (c === "") ? 0 : a === "" ? 1 : -1);
  return (
    <div className="min-h-screen bg-nuit-900 text-stone-200">
      <header className="relative h-[80vh] min-h-[480px] overflow-hidden">
        {photos[0] && <img src={photos[0].url} alt="" className="absolute inset-0 h-full w-full object-cover opacity-70" />}
        <div className="absolute inset-0 bg-gradient-to-t from-nuit-900 via-nuit-900/40 to-transparent" />
        <div className="relative mx-auto flex h-full max-w-6xl flex-col justify-end px-6 pb-14">
          <p className="mb-3 text-xs uppercase tracking-[0.4em] text-or-400">REZI Luxury 360 · {b.reference}</p>
          <h1 className="font-serif text-4xl leading-tight text-white md:text-6xl">{b.titre}</h1>
          <p className="mt-3 text-stone-300">{[b.quartier, b.commune, b.ville].filter(Boolean).join(" · ")}</p>
          <p className="mt-6 font-serif text-3xl text-or-400 [font-variant-numeric:lining-nums_tabular-nums]">{montant(prixPrincipal(b), b.devise)}<span className="ml-2 text-base text-stone-400">{LIBELLES_MODE[b.mode]}</span></p>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-20 px-6 py-16">
        <section className="grid grid-cols-2 gap-6 border-y border-white/10 py-8 text-center md:grid-cols-4">
          {[["Surface", b.surface_batie_m2 && `${b.surface_batie_m2} m²`], ["Terrain", b.surface_terrain_m2 && `${b.surface_terrain_m2} m²`],
            ["Chambres", b.nb_chambres], ["Salles d'eau", b.nb_salles_eau]].map(([l, v]) => (
            <div key={String(l)}><p className="font-serif text-3xl text-white [font-variant-numeric:lining-nums]">{v ?? "—"}</p><p className="mt-1 text-xs uppercase tracking-widest text-stone-400">{l}</p></div>
          ))}
        </section>

        {b.description && <section className="mx-auto max-w-3xl"><p className="whitespace-pre-line font-serif text-xl leading-relaxed text-stone-300">{b.description}</p></section>}

        {photos.length > 1 && (
          <section>
            <h2 className="mb-6 font-serif text-3xl text-white">{pieces.length > 1 ? "Les pièces" : "Galerie"}</h2>
            <div className="space-y-10">
              {pieces.map((piece) => (
                <div key={piece || "autres"}>
                  {pieces.length > 1 && <h3 className="mb-3 text-xs uppercase tracking-[0.3em] text-or-400">{piece || "Autres vues"}</h3>}
                  <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
                    {photos.filter((p) => (p.piece || "") === piece).map((p) => (
                      <button key={p.id} onClick={() => setPhoto(p.url)} className="group relative overflow-hidden" aria-label={`Agrandir ${p.piece ?? "la photo"}`}>
                        <img src={p.url} alt={p.piece ?? ""} loading="lazy" className="aspect-[4/3] w-full object-cover transition-transform duration-700 ease-[var(--ease-out)] group-hover:scale-105 motion-reduce:transition-none motion-reduce:group-hover:scale-100" />
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </section>
        )}

        {(scenes.length > 0 || visiteExterne) && (
          <section>
            <h2 className="mb-2 font-serif text-3xl text-white">Visite immersive 360°</h2>
            {scenes.length > 1 && <p className="mb-6 text-sm text-stone-400">{scenes.length} pièces — suivez les flèches dorées ou choisissez une pièce.</p>}
            {scenes.length > 0 ? <div className="text-or-400"><Suspense fallback={null}><Visite360 scenes={scenes} titre={b.titre} /></Suspense></div>
              : <iframe title="Visite 360°" src={visiteExterne!} className="h-[60vh] w-full rounded-2xl" sandbox="allow-scripts allow-same-origin allow-fullscreen" allow="fullscreen; xr-spatial-tracking" />}
          </section>
        )}

        {modele3d && (
          <section>
            <h2 className="mb-2 font-serif text-3xl text-white">Maquette 3D</h2>
            <p className="mb-6 text-sm text-stone-400">Maquette fournie par le propriétaire ou son architecte, à titre indicatif.</p>
            <div className="h-[60vh]"><Suspense fallback={null}><Visionneuse3D url={modele3d} fond="#16161b" /></Suspense></div>
            {/* Visite à la première personne (comme un jeu vidéo) : moteur du site, en plein écran */}
            <a href={`/?visite3d=${encodeURIComponent(modele3d)}&titre=${encodeURIComponent(b.titre)}`}
              className="mt-6 inline-flex min-h-12 items-center gap-2 rounded-full bg-or-400 px-6 font-medium text-nuit-900 transition-[scale] duration-150 active:scale-[0.97]">
              🚶 Visiter à pied, pièce par pièce
            </a>
          </section>
        )}

        {plans.length > 0 && (
          <section>
            <h2 className="mb-6 font-serif text-3xl text-white">Plans</h2>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">{plans.map((p) => <a key={p.id} href={p.url} target="_blank" rel="noopener noreferrer" className="border border-white/10 p-6 hover:border-or-400">{p.titre ?? "Plan"} <ArrowUpRight size={14} className="inline" aria-hidden /></a>)}</div>
          </section>
        )}

        {b.latitude != null && b.longitude != null && (
          <section className="grid grid-cols-1 gap-8 md:grid-cols-2">
            <div>
              <h2 className="mb-6 font-serif text-3xl text-white">Le quartier</h2>
              {env.donnees && Object.keys(env.donnees.plus_proches).length > 0 ? (
                <ul className="space-y-3">{Object.entries(env.donnees.plus_proches).map(([cat, p]) => (
                  <li key={cat} className="flex justify-between border-b border-white/10 pb-2"><span>{CATEGORIES[cat] ?? cat} — {p.nom}</span><span className="text-or-400">{p.distance_m < 1000 ? `${p.distance_m} m` : `${(p.distance_m / 1000).toFixed(1)} km`}</span></li>))}</ul>
              ) : <p className="text-stone-400">Informations sur le quartier à venir.</p>}
              {env.donnees?.alertes.length ? <p className="mt-4 text-sm text-amber-300">À noter : {env.donnees.alertes.join(", ")}</p> : null}
              {env.donnees && <p className="mt-4 text-xs text-stone-500">{env.donnees.avertissement}</p>}
            </div>
            <CarteBiens centre={[b.longitude, b.latitude]} zoom={15} hauteur="420px"
              biens={{ type: "FeatureCollection", features: [{ type: "Feature", geometry: { type: "Point", coordinates: [b.longitude, b.latitude] },
                properties: { titre: b.titre, reference: b.reference, prix: prixPrincipal(b) ?? 0, devise: b.devise } }] }} />
          </section>
        )}

        <Contact bien={b} />
      </main>

      {photo && (
        <div role="dialog" aria-modal="true" aria-label="Photo agrandie" className="rezi-dialogue fixed inset-0 z-50 grid place-items-center bg-black/90 p-4"
          onClick={() => setPhoto(null)}>
          <img src={photo} alt="" className="max-h-full max-w-full object-contain" />
          <button autoFocus onClick={() => setPhoto(null)} aria-label="Fermer"
            className="absolute right-4 top-4 grid h-11 w-11 place-items-center rounded-full border border-white/20 text-white transition-[background-color,scale] duration-150 ease-[var(--ease-out)] hover:bg-white/10 active:scale-95"><X size={20} aria-hidden /></button>
        </div>
      )}
    </div>
  );
}

function Contact({ bien }: { bien: Bien }) {
  const [f, setF] = useState({ nom: "", telephone: "", email: "", message: "", date: "", accord: false });
  const [etat, setEtat] = useState<string | null>(null);
  const envoyer = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api("/crm/contact", { method: "POST", json: { bien_id: bien.id, nom: f.nom, telephone: f.telephone || null, email: f.email || null,
        message: f.message || null, souhaite_visite: true, date_souhaitee: f.date ? new Date(f.date).toISOString() : null, consentement_contact: f.accord } });
      setEtat("Merci. Un conseiller vous contactera pour organiser votre visite privée.");
    } catch (err) { setEtat((err as Error).message); }
  };
  const champ = "w-full border-0 border-b border-white/20 bg-transparent px-0 py-3 text-white placeholder:text-stone-500 focus:border-or-400 focus:ring-0";
  return (
    <section className="mx-auto max-w-2xl text-center">
      <h2 className="font-serif text-4xl text-white">Visite privée</h2>
      <p className="mt-3 text-stone-400">Un conseiller dédié vous accompagne, sur place ou en visioconférence.</p>
      <form onSubmit={envoyer} className="mt-10 space-y-6 text-left">
        <input className={champ} placeholder="Nom" required minLength={2} value={f.nom} onChange={(e) => setF({ ...f, nom: e.target.value })} />
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
          <input className={champ} placeholder="Téléphone" type="tel" value={f.telephone} onChange={(e) => setF({ ...f, telephone: e.target.value })} />
          <input className={champ} placeholder="Email" type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
        </div>
        <input className={champ} type="datetime-local" aria-label="Date souhaitée" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} />
        <textarea className={champ} rows={3} placeholder="Message" value={f.message} onChange={(e) => setF({ ...f, message: e.target.value })} />
        <label className="flex items-start gap-3 text-sm text-stone-400"><input type="checkbox" required checked={f.accord} onChange={(e) => setF({ ...f, accord: e.target.checked })} className="mt-1" />J'accepte d'être recontacté(e) au sujet de ce bien.</label>
        {etat && <p role="status" className="text-or-400">{etat}</p>}
        <button type="submit" className="w-full border border-or-500 py-4 text-sm uppercase tracking-[0.3em] text-or-400 transition-[background-color,color,scale] duration-200 ease-[var(--ease-out)] active:scale-[0.99] hover:bg-or-500 hover:text-nuit-900">Demander une visite</button>
      </form>
    </section>
  );
}
