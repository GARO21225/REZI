import { useCallback, useRef, useState } from "react";

/** Clé aléatoire (crypto.randomUUID n'existe pas sur un site servi en http:// : getRandomValues, si). */
function nouvelleCle() {
  const o = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(o, (x) => x.toString(16).padStart(2, "0")).join("");
}

/**
 * Envoi d'un formulaire sans doublon :
 *  - un seul envoi à la fois (double clic, Entrée + clic : le second est ignoré) ;
 *  - une clé « Idempotency-Key » par formulaire : si la requête est renvoyée, le serveur rend
 *    l'objet déjà créé au lieu d'en créer un autre. `nouvelleSaisie()` après un succès, pour un
 *    formulaire qui sert plusieurs fois (ajouter un client, un paiement…).
 */
export function useEnvoi() {
  const cle = useRef(nouvelleCle());
  const enCours = useRef(false);
  const [envoi, setEnvoi] = useState(false);
  const lancer = useCallback(async (f: (cle: string) => Promise<unknown>) => {
    if (enCours.current) return;
    enCours.current = true;
    setEnvoi(true);
    try {
      await f(cle.current);
    } finally {
      enCours.current = false;
      setEnvoi(false);
    }
  }, []);
  const nouvelleSaisie = useCallback(() => { cle.current = nouvelleCle(); }, []);
  return { envoi, lancer, nouvelleSaisie };
}
