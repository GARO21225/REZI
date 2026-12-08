import { ArrowUpRight, LocateFixed, MoveRight, X } from "lucide-react";
import { lazy, Suspense, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, montant } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useApi } from "../lib/useApi";
import { useEnvoi } from "../lib/useEnvoi";
import { LIBELLES_MODE, LIBELLES_STATUT, prixPrincipal, type Bien } from "../lib/types";
import { Badge, Bouton, Carte, classeCarteLien, Champ, Etat, classeSaisie, classesBouton } from "../components/ui";
import { useDialogue } from "../components/Dialogue";
import type { Scene } from "../components/Visite360";

const Visite360 = lazy(() => import("../components/Visite360"));

const tonStatut = (s: string) => (["disponible", "sous_mandat"].includes(s) ? "vert" : s === "brouillon" ? "gris" : ["vendu", "loue"].includes(s) ? "encre" : "ambre");

export function ListeBiens() {
  const [q, setQ] = useState("");
  const { donnees, erreur, chargement } = useApi<Bien[]>(`/biens/?mes_biens=true&limit=200${q ? `&q=${encodeURIComponent(q)}` : ""}`);
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">Biens</h1>
        <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
          <input aria-label="Rechercher" placeholder="Titre, description, référence…" className={`${classeSaisie} min-w-0 flex-1 sm:w-64`} value={q} onChange={(e) => setQ(e.target.value)} />
          <Link to="/biens/nouveau" className={classesBouton()}>+ Nouveau bien</Link>
        </div>
      </div>
      <Etat chargement={chargement} erreur={erreur} vide={donnees?.length === 0}>
        <div className="rezi-cascade grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {donnees?.map((b) => (
            <Link key={b.id} to={`/biens/${b.id}`} className={`${classeCarteLien} group overflow-hidden`}>
              <div className="aspect-[16/10] bg-stone-100">
                {b.medias[0] && <img src={b.medias.find((m) => m.type === "photo")?.url ?? ""} alt="" loading="lazy" className="h-full w-full object-cover" />}
              </div>
              <div className="space-y-2 p-4">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-medium text-stone-500">{b.reference}</span>
                  <Badge ton={tonStatut(b.statut)}>{LIBELLES_STATUT[b.statut] ?? b.statut}</Badge>
                </div>
                <p className="line-clamp-1 font-semibold group-hover:text-ambre-700">{b.titre}</p>
                <p className="text-sm text-stone-500">{LIBELLES_MODE[b.mode]} · {[b.quartier, b.ville].filter(Boolean).join(", ") || "—"}</p>
                <p className="font-semibold tabular-nums">{montant(prixPrincipal(b), b.devise)}{b.mode === "location" ? " / mois" : b.mode === "location_saisonniere" ? " / nuit" : ""}</p>
              </div>
            </Link>
          ))}
        </div>
      </Etat>
    </div>
  );
}

const TYPES = ["appartement", "maison", "villa", "studio", "duplex", "chambre", "terrain", "bureau", "commerce", "entrepot", "immeuble", "hotel", "autre"];

export function NouveauBien() {
  const { organisation } = useAuth();
  const nav = useNavigate();
  const [f, setF] = useState({ titre: "", type_bien: "villa", mode: "vente", prix: "", devise: "XOF", ville: "Abidjan", quartier: "",
    nb_chambres: "", surface_batie_m2: "", latitude: "", longitude: "", description: "", luxe: false });
  const [erreur, setErreur] = useState<string | null>(null);
  const { envoi, lancer } = useEnvoi();
  const maj = (k: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
    setF({ ...f, [k]: e.target.type === "checkbox" ? (e.target as HTMLInputElement).checked : e.target.value });
  const soumettre = async (e: React.FormEvent) => {
    e.preventDefault();
    const champPrix = f.mode === "location" ? "loyer_mensuel" : f.mode === "location_saisonniere" ? "prix_nuit" : "prix_vente";
    const nombre = (v: string) => (v === "" ? null : Number(v));
    await lancer(async (cle) => { try {
      const b = await api<Bien>("/biens/", { method: "POST", cle, json: {
        titre: f.titre, type_bien: f.type_bien, mode: f.mode, devise: f.devise, ville: f.ville, quartier: f.quartier || null,
        description: f.description || null, luxe: f.luxe, organisation_id: organisation?.id ?? null, [champPrix]: f.prix || null,
        nb_chambres: nombre(f.nb_chambres), surface_batie_m2: f.surface_batie_m2 || null,
        latitude: nombre(f.latitude), longitude: nombre(f.longitude) } });
      nav(`/biens/${b.id}`);
    } catch (err) { setErreur((err as Error).message); } });
  };
  const geolocaliser = () => navigator.geolocation?.getCurrentPosition((p) =>
    setF((x) => ({ ...x, latitude: p.coords.latitude.toFixed(6), longitude: p.coords.longitude.toFixed(6) })));
  return (
    <Carte titre="Nouveau bien" className="mx-auto max-w-3xl">
      <form onSubmit={soumettre} className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="md:col-span-2"><Champ libelle="Titre"><input className={classeSaisie} required minLength={3} value={f.titre} onChange={maj("titre")} /></Champ></div>
        <Champ libelle="Type"><select className={classeSaisie} value={f.type_bien} onChange={maj("type_bien")}>{TYPES.map((t) => <option key={t}>{t}</option>)}</select></Champ>
        <Champ libelle="Mode"><select className={classeSaisie} value={f.mode} onChange={maj("mode")}>{Object.entries(LIBELLES_MODE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Champ>
        <Champ libelle="Prix"><input className={classeSaisie} inputMode="decimal" value={f.prix} onChange={maj("prix")} /></Champ>
        <Champ libelle="Devise"><select className={classeSaisie} value={f.devise} onChange={maj("devise")}><option>XOF</option><option>EUR</option><option>USD</option></select></Champ>
        <Champ libelle="Ville"><input className={classeSaisie} value={f.ville} onChange={maj("ville")} /></Champ>
        <Champ libelle="Quartier"><input className={classeSaisie} value={f.quartier} onChange={maj("quartier")} /></Champ>
        <Champ libelle="Chambres"><input className={classeSaisie} inputMode="numeric" value={f.nb_chambres} onChange={maj("nb_chambres")} /></Champ>
        <Champ libelle="Surface bâtie (m²)"><input className={classeSaisie} inputMode="decimal" value={f.surface_batie_m2} onChange={maj("surface_batie_m2")} /></Champ>
        <Champ libelle="Latitude"><input className={classeSaisie} inputMode="decimal" value={f.latitude} onChange={maj("latitude")} /></Champ>
        <Champ libelle="Longitude"><input className={classeSaisie} inputMode="decimal" value={f.longitude} onChange={maj("longitude")} /></Champ>
        <div className="md:col-span-2 flex flex-wrap items-center gap-4">
          <Bouton type="button" variante="secondaire" onClick={geolocaliser}><LocateFixed size={16} aria-hidden /> Ma position actuelle (sur le terrain)</Bouton>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.luxe} onChange={maj("luxe")} /> Vitrine REZI Luxury 360</label>
        </div>
        <div className="md:col-span-2"><Champ libelle="Description"><textarea className={classeSaisie} rows={5} value={f.description} onChange={maj("description")} /></Champ></div>
        {erreur && <p role="alert" className="md:col-span-2 rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{erreur}</p>}
        <div className="md:col-span-2"><Bouton type="submit" disabled={envoi}>{envoi ? "Enregistrement…" : "Enregistrer en brouillon"}</Bouton></div>
      </form>
    </Carte>
  );
}

export function DetailBien() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { confirmer } = useDialogue();
  const { donnees: b, erreur, chargement, recharger } = useApi<Bien>(`/biens/${id}`);
  const [message, setMessage] = useState<string | null>(null);
  const agir = async (f: () => Promise<unknown>, ok: string) => {
    setMessage(null);
    try { await f(); setMessage(ok); recharger(); } catch (e) { setMessage((e as Error).message); }
  };
  const basculerLuxe = () => {
    if (!b) return;
    const champs = ["titre", "description", "type_bien", "categorie", "mode", "organisation_id", "prix_vente", "loyer_mensuel",
      "prix_nuit", "devise", "surface_terrain_m2", "surface_batie_m2", "nb_pieces", "nb_chambres", "nb_salles_eau", "equipements",
      "adresse", "ville", "commune", "quartier", "latitude", "longitude", "parcelle_id", "batiment_id", "lot_id", "video_url",
      "visite_360_url", "modele_3d_url"] as const;
    const corps: Record<string, unknown> = Object.fromEntries(champs.map((k) => [k, (b as unknown as Record<string, unknown>)[k] ?? null]));
    corps.luxe = !b.luxe;
    agir(() => api(`/biens/${b.id}`, { method: "PUT", json: corps }), b.luxe ? "Vitrine Luxury 360 désactivée" : "Vitrine Luxury 360 activée");
  };
  return (
    <Etat chargement={chargement} erreur={erreur}>
      {b && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="text-sm text-stone-500">{b.reference} · {LIBELLES_MODE[b.mode]} · {b.type_bien}</p>
              <h1 className="text-2xl font-semibold">{b.titre}</h1>
              <p className="mt-1 text-xl font-semibold tabular-nums text-ambre-700">{montant(prixPrincipal(b), b.devise)}</p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Badge ton={tonStatut(b.statut)}>{LIBELLES_STATUT[b.statut]}</Badge>
              {b.peut_modifier && (
                <select aria-label="Changer le statut" className={`${classeSaisie} w-48`} value={b.statut}
                  onChange={(e) => agir(() => api(`/biens/${b.id}/statut`, { method: "POST", json: { statut: e.target.value } }), "Statut mis à jour")}>
                  {Object.entries(LIBELLES_STATUT).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              )}
              {b.peut_modifier && (
                <label className="flex min-h-11 items-center gap-2 rounded-xl border border-stone-300 px-3 text-sm">
                  <input type="checkbox" checked={b.luxe} onChange={basculerLuxe} /> Vitrine Luxury 360
                </label>
              )}
              {b.luxe && <Link to={`/luxe/${b.id}`} className="rounded-xl bg-nuit-900 px-3 py-2 text-sm text-or-400"><span className="inline-flex items-center gap-1.5">Voir la vitrine 360 <ArrowUpRight size={15} aria-hidden /></span></Link>}
              {b.peut_modifier && (
                <Bouton variante="secondaire" onClick={async () => {
                  if (!(await confirmer({ titre: "Retirer ce bien ?", danger: true, bouton: "Retirer", message: <>« {b.titre} » n'apparaîtra plus dans les listes. Rien n'est effacé : il reste dans l'historique.</> }))) return;
                  try { await api(`/biens/${b.id}`, { method: "DELETE" }); navigate("/biens"); } catch (e) { setMessage((e as Error).message); }
                }}>Retirer ce bien</Bouton>
              )}
            </div>
          </div>
          {message && <p role="status" className="rounded-xl bg-stone-100 p-3 text-sm">{message}</p>}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <Carte titre="Médias" className="lg:col-span-2">
              {b.medias.length === 0 ? <p className="text-sm text-stone-500">Aucun média.</p> : (
                <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
                  {b.medias.map((m) => (
                    <div key={m.id} className="relative">
                      {m.type === "photo"
                        ? <img src={m.url} alt={m.piece ?? ""} loading="lazy" className="aspect-[4/3] w-full rounded-xl object-cover" />
                        : <a href={m.url} target="_blank" rel="noopener noreferrer" className="grid aspect-[4/3] place-items-center rounded-xl bg-stone-100 p-2 text-center text-sm">
                            {LIBELLES_MEDIA[m.type] ?? m.type}{m.titre ? <span className="block text-xs text-stone-500">{m.titre}</span> : null}
                          </a>}
                      {m.piece && <span className="absolute bottom-1.5 left-1.5 rounded-md bg-stone-900/75 px-2 py-0.5 text-xs text-white">{m.piece}</span>}
                      {b.peut_modifier && (
                        <button aria-label={`Retirer ${LIBELLES_MEDIA[m.type] ?? "ce média"}${m.piece ? ` (${m.piece})` : ""}`}
                          className="absolute right-1.5 top-1.5 grid h-9 w-9 place-items-center rounded-full bg-white/90 text-rose-700 shadow"
                          onClick={async () => (await confirmer({ titre: "Retirer ce média ?", danger: true, bouton: "Retirer" })) && agir(() => api(`/biens/${b.id}/medias/${m.id}`, { method: "DELETE" }), "Média retiré")}><X size={16} aria-hidden /></button>
                      )}
                    </div>
                  ))}
                </div>
              )}
              {b.peut_modifier && <AjoutMedia bienId={b.id} pieces={[...new Set(b.medias.map((m) => m.piece).filter(Boolean) as string[])]}
                onAjout={(ok) => { setMessage(ok); recharger(); }} onErreur={setMessage} />}
            </Carte>
            {b.peut_modifier && b.medias.filter((m) => m.type === "visite_360" && m.url.startsWith("/uploads/")).length > 1 && (
              <EditeurPassages bienId={b.id} scenes={b.medias.filter((m) => m.type === "visite_360" && m.url.startsWith("/uploads/"))}
                onMaj={(ok) => { setMessage(ok); recharger(); }} onErreur={setMessage} />
            )}
            <Carte titre="Caractéristiques">
              <dl className="grid grid-cols-2 gap-y-2 text-sm">
                <dt className="text-stone-500">Chambres</dt><dd>{b.nb_chambres ?? "—"}</dd>
                <dt className="text-stone-500">Pièces</dt><dd>{b.nb_pieces ?? "—"}</dd>
                <dt className="text-stone-500">Surface bâtie</dt><dd>{b.surface_batie_m2 ? `${b.surface_batie_m2} m²` : "—"}</dd>
                <dt className="text-stone-500">Terrain</dt><dd>{b.surface_terrain_m2 ? `${b.surface_terrain_m2} m²` : "—"}</dd>
                <dt className="text-stone-500">Localisation</dt><dd>{[b.quartier, b.commune, b.ville].filter(Boolean).join(", ") || "—"}</dd>
              </dl>
              {b.description && <p className="mt-4 whitespace-pre-line text-sm text-stone-700">{b.description}</p>}
            </Carte>
          </div>
        </div>
      )}
    </Etat>
  );
}

const LIBELLES_MEDIA: Record<string, string> = {
  photo: "Photo", visite_360: "Visite 360°", modele_3d: "Maquette 3D", video: "Vidéo", plan: "Plan",
};
const AIDE_MEDIA: Record<string, { accept: string; aide: string; url: boolean }> = {
  photo: { accept: "image/jpeg,image/png,image/webp", aide: "Photo JPEG, PNG ou WebP.", url: false },
  visite_360: { accept: "image/jpeg,image/png,image/webp", aide: "Photo 360° (caméra 360° ou mode « Photo Sphere », format 2:1 : immersion complète) ou panorama pris au téléphone (affiché sur l'angle qu'il couvre). Ou lien https d'une visite déjà hébergée (Matterport, Kuula…).", url: true },
  modele_3d: { accept: ".glb", aide: "Maquette 3D au format .glb (fournie par un architecte ou un prestataire de relevé 3D), ou lien https vers un fichier .glb.", url: true },
  video: { accept: "", aide: "Lien https de la vidéo (YouTube, Vimeo…).", url: true },
  plan: { accept: "image/jpeg,image/png,application/pdf", aide: "Plan en image ou PDF.", url: false },
};

function AjoutMedia({ bienId, pieces, onAjout, onErreur }: { bienId: number; pieces: string[]; onAjout: (m: string) => void; onErreur: (m: string) => void }) {
  const [type, setType] = useState("photo");
  const [fichier, setFichier] = useState<File | null>(null);
  const [url, setUrl] = useState("");
  const [titre, setTitre] = useState("");
  const [piece, setPiece] = useState("");
  const [envoi, setEnvoi] = useState(false);
  const info = AIDE_MEDIA[type];
  const envoyer = async (e: React.FormEvent) => {
    e.preventDefault();
    const corps = new FormData();
    corps.append("type", type);
    if (titre.trim()) corps.append("titre", titre.trim());
    if (piece.trim()) corps.append("piece", piece.trim());
    if (fichier) corps.append("fichier", fichier);
    else if (url.trim()) corps.append("url", url.trim());
    else { onErreur(info.accept ? "Choisissez un fichier ou indiquez un lien https." : "Indiquez un lien https."); return; }
    if (envoi) return;   // double clic : un seul envoi
    setEnvoi(true);
    try {
      await api(`/biens/${bienId}/medias`, { method: "POST", body: corps });
      onAjout(`${LIBELLES_MEDIA[type]} ajoutée`);
      setFichier(null); setUrl(""); setTitre("");   // la pièce reste : plusieurs photos d'une même pièce à la suite
      (e.target as HTMLFormElement).reset();
    } catch (err) { onErreur((err as Error).message); }
    finally { setEnvoi(false); }
  };
  return (
    <form onSubmit={envoyer} className="mt-4 space-y-3 border-t border-stone-100 pt-4">
      <p className="text-sm font-medium">Ajouter un média</p>
      <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Type de média">
        {Object.entries(LIBELLES_MEDIA).map(([k, v]) => (
          <button key={k} type="button" role="radio" aria-checked={type === k} onClick={() => { setType(k); setFichier(null); setUrl(""); }}
            className={`min-h-11 rounded-xl border px-3 text-sm ${type === k ? "border-ambre-500 bg-ambre-50 text-ambre-700" : "border-stone-300"}`}>{v}</button>
        ))}
      </div>
      <p className="text-xs text-stone-500">{info.aide}</p>
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {info.accept && (
          <Champ libelle="Fichier">
            <input type="file" accept={info.accept} capture={type === "photo" ? "environment" : undefined} className={classeSaisie}
              onChange={(e) => setFichier(e.target.files?.[0] ?? null)} />
          </Champ>
        )}
        {info.url && (
          <Champ libelle={info.accept ? "… ou lien https" : "Lien https"}>
            <input type="url" placeholder="https://" className={classeSaisie} value={url} disabled={!!fichier} onChange={(e) => setUrl(e.target.value)} />
          </Champ>
        )}
        {(type === "photo" || type === "visite_360") && (
          <Champ libelle="Pièce (Salon, Cuisine, Chambre 1…)">
            <input className={classeSaisie} list="pieces-du-bien" value={piece} onChange={(e) => setPiece(e.target.value)} />
            <datalist id="pieces-du-bien">
              {[...new Set([...pieces, "Entrée", "Salon", "Salle à manger", "Cuisine", "Chambre 1", "Chambre 2", "Salle d'eau", "Terrasse", "Jardin", "Piscine", "Façade"])].map((p) => <option key={p} value={p} />)}
            </datalist>
          </Champ>
        )}
        <Champ libelle="Titre (facultatif)"><input className={classeSaisie} value={titre} onChange={(e) => setTitre(e.target.value)} /></Champ>
      </div>
      <Bouton type="submit" disabled={envoi}>{envoi ? "Envoi…" : `Ajouter ${LIBELLES_MEDIA[type].toLowerCase()}`}</Bouton>
    </form>
  );
}

/** Visite à plusieurs pièces : placer, dans chaque panorama, les flèches qui mènent aux autres pièces. */
function EditeurPassages({ bienId, scenes, onMaj, onErreur }: {
  bienId: number; scenes: Scene[]; onMaj: (m: string) => void; onErreur: (m: string) => void;
}) {
  const [courante, setCourante] = useState(scenes[0].id);
  const [cible, setCible] = useState<number | "">("");
  const scene = scenes.find((s) => s.id === courante) ?? scenes[0];
  const nom = (id: number) => { const i = scenes.findIndex((s) => s.id === id); return scenes[i]?.piece || `Pièce ${i + 1}`; };
  const enregistrer = (liens: Scene["liens"], ok: string) =>
    api(`/biens/${bienId}/medias/${scene.id}`, { method: "PATCH", json: { liens } }).then(() => onMaj(ok)).catch((e) => onErreur((e as Error).message));
  const placer = (pos: { yaw: number; pitch: number }) => {
    if (cible === "") { onErreur("Choisissez d'abord la pièce vers laquelle mène le passage."); return; }
    enregistrer([...(scene.liens ?? []), { vers: cible, ...pos, texte: nom(cible) }], `Passage vers « ${nom(cible)} » placé`);
    setCible("");
  };
  return (
    <Carte titre="Visite à plusieurs pièces : passages" className="lg:col-span-3">
      <ol className="mb-3 list-decimal space-y-1 pl-5 text-sm text-stone-600">
        <li>Choisissez la pièce affichée avec les boutons sous la visite.</li>
        <li>Choisissez la pièce de destination ci-dessous.</li>
        <li>Cliquez dans l'image à l'endroit du passage (porte, couloir) : une flèche y est placée.</li>
      </ol>
      <div className="mb-3 flex flex-wrap items-end gap-3">
        <Champ libelle={`Depuis « ${nom(scene.id)} », passage vers`}>
          <select className={`${classeSaisie} w-64`} value={cible} onChange={(e) => setCible(e.target.value ? Number(e.target.value) : "")}>
            <option value="">— choisir —</option>
            {scenes.filter((s) => s.id !== scene.id).map((s) => <option key={s.id} value={s.id}>{nom(s.id)}</option>)}
          </select>
        </Champ>
        {cible !== "" && <p className="pb-2 text-sm font-medium text-ambre-700">Cliquez maintenant dans l'image.</p>}
      </div>
      <div className={cible !== "" ? "cursor-crosshair" : ""}>
        <Suspense fallback={<p className="text-sm">Chargement…</p>}>
          <Visite360 scenes={scenes} depart={courante} onScene={setCourante} onPlacer={placer} />
        </Suspense>
      </div>
      {(scene.liens ?? []).length > 0 && (
        <ul className="mt-3 flex flex-wrap gap-2">
          {(scene.liens ?? []).map((l, i) => (
            <li key={i} className="flex items-center gap-1 rounded-full bg-stone-100 py-1 pl-3 pr-1 text-sm">
              <MoveRight size={14} aria-hidden /> {l.texte || nom(l.vers)}
              <button aria-label={`Retirer le passage vers ${l.texte || nom(l.vers)}`} className="grid h-8 w-8 place-items-center rounded-full text-rose-700 hover:bg-white"
                onClick={() => enregistrer((scene.liens ?? []).filter((_, j) => j !== i), "Passage retiré")}><X size={15} aria-hidden /></button>
            </li>
          ))}
        </ul>
      )}
    </Carte>
  );
}
