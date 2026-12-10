import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, dateFr, montant } from "../lib/api";
import { useApi } from "../lib/useApi";
import type { Dossier } from "../lib/types";
import { Badge, Bouton, Carte, classeCarteLien, Etat, classeSaisie } from "../components/ui";
import { useDialogue } from "../components/Dialogue";

interface Resume { id: number; reference: string; statut: string; progression_pct: number; mes_roles: string[] }

export function ListeTransactions() {
  const { donnees, erreur, chargement } = useApi<Resume[]>("/transactions/");
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-semibold">Transactions</h1>
      <Etat chargement={chargement} erreur={erreur} vide={donnees?.length === 0}>
        <div className="rezi-cascade grid grid-cols-1 gap-3 md:grid-cols-2">
          {donnees?.map((t) => (
            <Link key={t.id} to={`/transactions/${t.id}`} className={`${classeCarteLien} p-4`}>
              <div className="flex items-center justify-between"><span className="font-semibold">{t.reference}</span><Badge ton={t.statut === "finalisee" ? "vert" : t.statut === "annulee" ? "rouge" : "encre"}>{t.statut}</Badge></div>
              <div className="mt-3 h-2 rounded-full bg-stone-100"><div className="h-2 rounded-full bg-ambre-400" style={{ width: `${t.progression_pct}%` }} /></div>
              <p className="mt-2 text-sm text-stone-500">{t.progression_pct} % · mon rôle : {t.mes_roles.join(", ")}</p>
            </Link>
          ))}
        </div>
      </Etat>
    </div>
  );
}

interface Msg { id: number; systeme: boolean; auteur: string; contenu: string; date: string }

export function DetailTransaction() {
  const { id } = useParams();
  const { donnees: d, erreur, chargement, recharger } = useApi<Dossier>(`/transactions/${id}`);
  const fil = useApi<Msg[]>(`/transactions/${id}/messages`);
  const [texte, setTexte] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const { saisir, confirmer } = useDialogue();
  const valider = async (code: string, sauter = false) => {
    let commentaire: string | null = null;
    if (sauter) {
      // « Annuler » n'envoie plus rien (avant : prompt() renvoyait null… et l'étape était validée quand même)
      if (!(await confirmer({ titre: "Passer cette étape ?", message: "L'étape facultative sera marquée « sautée ».", bouton: "Passer l'étape" }))) return;
    } else {
      const v = await saisir({ titre: "Valider l'étape", bouton: "Valider", champs: [{ nom: "commentaire", libelle: "Commentaire (facultatif)", type: "textarea" }] });
      if (!v) return;
      commentaire = v.commentaire.trim() || null;
    }
    try { await api(`/transactions/${id}/etapes/${code}/valider`, { method: "POST", json: { commentaire, sauter } }); recharger(); fil.recharger(); setMsg(null); }
    catch (e) { setMsg((e as Error).message); }
  };
  const envoyer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!texte.trim()) return;
    await api(`/transactions/${id}/messages`, { method: "POST", json: { contenu: texte } });
    setTexte("");
    fil.recharger();
  };
  return (
    <Etat chargement={chargement} erreur={erreur}>
      {d && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="text-sm text-stone-500">{d.reference} · {d.bien?.reference}</p>
              <h1 className="text-2xl font-semibold">{d.bien?.titre}</h1>
              <p className="text-lg tabular-nums text-ambre-700">{montant(d.montant, d.devise)}</p>
            </div>
            <div className="text-right"><Badge ton="encre">{d.statut}</Badge><p className="mt-2 text-sm text-stone-500">Mon rôle : {d.mes_roles.join(", ")}</p></div>
          </div>
          {msg && <p role="alert" className="rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{msg}</p>}
          <p className="rounded-xl bg-amber-50 p-3 text-xs text-amber-900">REZI coordonne le dossier ; chaque étape réglementée est validée par le professionnel qui en a la responsabilité (notaire, géomètre, expert, banque).</p>
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-5">
            <Carte titre={`Étapes — ${d.progression_pct} %`} className="lg:col-span-3">
              <ol className="relative space-y-3 border-l-2 border-stone-200 pl-5">
                {d.etapes.map((e) => (
                  <li key={e.id} className="relative">
                    <span className={`absolute -left-[27px] top-1 h-3.5 w-3.5 rounded-full border-2 border-white ${e.statut === "validee" ? "bg-emerald-500" : e.statut === "en_cours" ? "bg-ambre-400" : e.statut === "sautee" ? "bg-stone-300" : "bg-stone-200"}`} />
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className={`text-sm ${e.statut === "en_cours" ? "font-semibold" : ""}`}>{e.libelle}</p>
                      <span className="text-xs text-stone-500">validée par : {e.validateur}{e.facultative ? " · facultative" : ""}</span>
                    </div>
                    {e.documents_requis.length > 0 && <p className="text-xs text-stone-500">Documents requis : {e.documents_requis.join(", ")}</p>}
                    {e.commentaire && <p className="text-xs italic text-stone-600">« {e.commentaire} » · {dateFr(e.validee_le)}</p>}
                    {e.je_peux_valider && <div className="mt-2 flex gap-2"><Bouton onClick={() => valider(e.code)}>Valider l'étape</Bouton>{e.facultative && <Bouton variante="secondaire" onClick={() => valider(e.code, true)}>Sauter</Bouton>}</div>}
                  </li>
                ))}
              </ol>
            </Carte>
            <div className="space-y-4 lg:col-span-2">
              <Carte titre="Participants">
                <ul className="space-y-1 text-sm">{d.participants.map((p) => <li key={p.id} className="flex justify-between"><span>{p.nom}</span><Badge>{p.role}</Badge></li>)}</ul>
              </Carte>
              <Carte titre="Documents">
                {d.documents.length === 0 ? <p className="text-sm text-stone-500">Aucun document visible.</p> :
                  <ul className="space-y-1 text-sm">{d.documents.map((x) => <li key={x.id}>{x.nom} <span className="text-xs text-stone-500">({x.type}{x.roles_autorises.length ? ` · ${x.roles_autorises.join(", ")}` : ""})</span></li>)}</ul>}
              </Carte>
              <Carte titre="Discussion du dossier">
                <ul className="mb-3 max-h-72 space-y-2 overflow-y-auto text-sm">
                  {fil.donnees?.map((m) => <li key={m.id} className={m.systeme ? "text-xs italic text-stone-500" : ""}><b>{m.systeme ? "" : `${m.auteur} : `}</b>{m.contenu}</li>)}
                </ul>
                <form onSubmit={envoyer} className="flex gap-2"><input aria-label="Message" className={classeSaisie} value={texte} onChange={(e) => setTexte(e.target.value)} /><Bouton type="submit">Envoyer</Bouton></form>
              </Carte>
            </div>
          </div>
        </div>
      )}
    </Etat>
  );
}
