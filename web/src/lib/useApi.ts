import { useCallback, useEffect, useState } from "react";
import { api } from "./api";

/** Charge une ressource de l'API ; `recharger()` après une modification. */
export function useApi<T>(chemin: string | null) {
  const [donnees, setDonnees] = useState<T | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);
  const recharger = useCallback(async () => {
    if (!chemin) return;
    setChargement(true);
    setErreur(null);
    try {
      setDonnees(await api<T>(chemin));
    } catch (e) {
      setErreur((e as Error).message);
    } finally {
      setChargement(false);
    }
  }, [chemin]);
  useEffect(() => { recharger(); }, [recharger]);
  return { donnees, erreur, chargement, recharger };
}
