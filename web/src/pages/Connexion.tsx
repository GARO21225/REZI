import { ArrowRight, ArrowLeftRight, MapPinned, Rotate3d } from "lucide-react";
import { useState } from "react";
import { useAuth } from "../lib/auth";
import { Bouton, Champ, classeSaisie } from "../components/ui";

const ATOUTS = [
  { icone: MapPinned, texte: "Vos biens, vos prospects et vos visites sur une même carte" },
  { icone: ArrowLeftRight, texte: "Ventes et locations suivies étape par étape avec notaire, géomètre et banque" },
  { icone: Rotate3d, texte: "Visites 360° et maquettes 3D pour vos biens d'exception" },
];

export function Connexion() {
  const { connecter } = useAuth();
  const [email, setEmail] = useState("");
  const [mdp, setMdp] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);
  const soumettre = async (e: React.FormEvent) => {
    e.preventDefault();
    if (envoi) return;
    setEnvoi(true);
    setErreur(null);
    try { await connecter(email, mdp); } catch (err) { setErreur((err as Error).message); } finally { setEnvoi(false); }
  };
  return (
    <div className="grid min-h-dvh lg:grid-cols-[1.1fr_1fr]">
      {/* Panneau d'identité : l'encre et l'or du site public, relevé topographique */}
      <aside className="rezi-relief relative flex flex-col justify-between overflow-hidden bg-encre-950 px-6 py-6 text-white lg:px-14 lg:py-12">
        <div className="rezi-cascade flex items-center gap-2.5">
          <span className="grid h-10 w-10 place-items-center rounded-[11px] bg-ambre-400 font-display text-xl font-bold text-encre-950">R</span>
          <span className="font-display text-2xl font-semibold tracking-[0.04em]">REZI</span>
        </div>
        <div className="rezi-cascade hidden max-w-lg lg:block">
          <p className="font-mono text-xs tracking-[0.25em] text-ambre-300/80">ESPACE PROFESSIONNEL</p>
          <h1 className="mt-4 text-5xl leading-[1.05] text-white">L'immobilier,<br /><span className="text-ambre-400">sur la carte.</span></h1>
          <ul className="mt-10 space-y-5">
            {ATOUTS.map((a) => (
              <li key={a.texte} className="flex items-start gap-4 text-[15px] leading-snug text-stone-300">
                <span className="mt-0.5 grid h-9 w-9 shrink-0 place-items-center rounded-full border border-white/10 bg-white/[0.04]"><a.icone size={17} className="text-ambre-400" aria-hidden /></span>
                {a.texte}
              </li>
            ))}
          </ul>
        </div>
        <p className="hidden font-mono text-[11px] tracking-wider text-encre-400 lg:block">Abidjan · 5°20′N 4°01′O — Côte d'Ivoire</p>
      </aside>

      <main className="flex items-center justify-center bg-papier px-5 py-10">
        <form onSubmit={soumettre} className="rezi-cascade w-full max-w-sm space-y-5">
          <div>
            <h1 className="text-3xl text-encre-950 lg:text-[34px]">Connexion</h1>
            <p className="mt-1.5 text-sm text-stone-500">Agences, gestionnaires et professionnels de l'immobilier.</p>
          </div>
          <Champ libelle="E-mail"><input className={classeSaisie} type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} /></Champ>
          <Champ libelle="Mot de passe"><input className={classeSaisie} type="password" autoComplete="current-password" required value={mdp} onChange={(e) => setMdp(e.target.value)} /></Champ>
          {erreur && <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{erreur}</p>}
          <Bouton type="submit" disabled={envoi} className="w-full py-2.5">
            {envoi ? "Connexion…" : <>Se connecter <ArrowRight size={16} aria-hidden /></>}
          </Bouton>
          <p className="pt-2 text-center text-xs text-stone-500">Vous cherchez un logement ? <a href="/" className="font-medium text-ambre-700 underline-offset-4 hover:underline">Voir les annonces REZI</a></p>
        </form>
      </main>
    </div>
  );
}
