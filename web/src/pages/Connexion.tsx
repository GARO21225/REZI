import { useState } from "react";
import { useAuth } from "../lib/auth";
import { Bouton, Champ, classeSaisie } from "../components/ui";

export function Connexion() {
  const { connecter } = useAuth();
  const [email, setEmail] = useState("");
  const [mdp, setMdp] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);
  const soumettre = async (e: React.FormEvent) => {
    e.preventDefault();
    setEnvoi(true);
    setErreur(null);
    try { await connecter(email, mdp); } catch (err) { setErreur((err as Error).message); } finally { setEnvoi(false); }
  };
  return (
    <div className="grid min-h-screen place-items-center bg-gradient-to-br from-slate-900 to-indigo-950 p-4">
      <form onSubmit={soumettre} className="w-full max-w-sm space-y-4 rounded-3xl bg-white p-8 shadow-2xl">
        <div>
          <p className="font-serif text-3xl font-bold tracking-wide text-slate-900">REZI Pro</p>
          <p className="text-sm text-slate-500">Agences, gestionnaires et professionnels de l'immobilier</p>
        </div>
        <Champ libelle="Email"><input className={classeSaisie} type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} /></Champ>
        <Champ libelle="Mot de passe"><input className={classeSaisie} type="password" autoComplete="current-password" required value={mdp} onChange={(e) => setMdp(e.target.value)} /></Champ>
        {erreur && <p role="alert" className="rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{erreur}</p>}
        <Bouton type="submit" disabled={envoi} className="w-full">{envoi ? "Connexion…" : "Se connecter"}</Bouton>
      </form>
    </div>
  );
}
