import { useApi } from "../lib/useApi";
import CarteBiens from "../components/CarteBiens";
import { Etat } from "../components/ui";

export function PageCarte() {
  const biens = useApi<GeoJSON.FeatureCollection>("/sig/export?couche=biens");
  const zones = useApi<GeoJSON.FeatureCollection>("/sig/export?couche=zones");
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">Carte</h1>
        <p className="text-sm text-stone-500">Biens publiés et couches de zones importées (avec leur source).</p>
      </div>
      <Etat erreur={biens.erreur}>
        <CarteBiens biens={biens.donnees ?? undefined} zones={zones.donnees ?? undefined} />
      </Etat>
    </div>
  );
}
