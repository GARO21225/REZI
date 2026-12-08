import { lazy, Suspense } from "react";
import { DialogueProvider } from "./components/Dialogue";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { FournisseurAuth, useAuth } from "./lib/auth";
import { Layout } from "./components/Layout";
import { Connexion } from "./pages/Connexion";

// Chargement à la demande : chaque écran n'est téléchargé que s'il est ouvert
const TableauDeBord = lazy(() => import("./pages/TableauDeBord").then((m) => ({ default: m.TableauDeBord })));
const ListeBiens = lazy(() => import("./pages/Biens").then((m) => ({ default: m.ListeBiens })));
const NouveauBien = lazy(() => import("./pages/Biens").then((m) => ({ default: m.NouveauBien })));
const DetailBien = lazy(() => import("./pages/Biens").then((m) => ({ default: m.DetailBien })));
const Crm = lazy(() => import("./pages/Crm").then((m) => ({ default: m.Crm })));
const ListeTransactions = lazy(() => import("./pages/Transactions").then((m) => ({ default: m.ListeTransactions })));
const DetailTransaction = lazy(() => import("./pages/Transactions").then((m) => ({ default: m.DetailTransaction })));
const PageCarte = lazy(() => import("./pages/Carte").then((m) => ({ default: m.PageCarte })));
const Patrimoine = lazy(() => import("./pages/Patrimoine").then((m) => ({ default: m.Patrimoine })));
const Locations = lazy(() => import("./pages/Location").then((m) => ({ default: m.Locations })));
const DetailBail = lazy(() => import("./pages/Location").then((m) => ({ default: m.DetailBail })));
const Agence = lazy(() => import("./pages/Agence").then((m) => ({ default: m.Agence })));
const Luxe = lazy(() => import("./pages/Luxe").then((m) => ({ default: m.Luxe })));

function EspacePro() {
  const { utilisateur, chargement } = useAuth();
  if (chargement) return <p className="p-8 text-sm text-stone-500">Chargement…</p>;
  if (!utilisateur) return <Connexion />;
  return <Layout />;
}

export default function App() {
  return (
    <FournisseurAuth>
      <DialogueProvider>
      <BrowserRouter basename="/pro">
        <Suspense fallback={<p className="p-8 text-sm text-stone-500">Chargement…</p>}>
          <Routes>
            <Route path="/luxe/:id" element={<Luxe />} />
            <Route element={<EspacePro />}>
              <Route index element={<TableauDeBord />} />
              <Route path="biens" element={<ListeBiens />} />
              <Route path="biens/nouveau" element={<NouveauBien />} />
              <Route path="biens/:id" element={<DetailBien />} />
              <Route path="crm" element={<Crm />} />
              <Route path="transactions" element={<ListeTransactions />} />
              <Route path="transactions/:id" element={<DetailTransaction />} />
              <Route path="locations" element={<Locations />} />
              <Route path="locations/:id" element={<DetailBail />} />
              <Route path="agence" element={<Agence />} />
              <Route path="carte" element={<PageCarte />} />
              <Route path="patrimoine" element={<Patrimoine />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </Suspense>
      </BrowserRouter>
      </DialogueProvider>
    </FournisseurAuth>
  );
}
