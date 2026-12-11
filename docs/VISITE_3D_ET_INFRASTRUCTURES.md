# REZI — Visite 3D à pied et carte des infrastructures

## 1. Visite 3D à pied (comme dans un jeu vidéo)

Le visiteur entre dans la maison et s'y promène à la première personne :

| Appareil | Commandes |
|---|---|
| Ordinateur | clic pour entrer · souris pour regarder · **Z Q S D** (ou W A S D, flèches) pour marcher · **Maj** pour aller plus vite · **Échap** pour reprendre la souris |
| Téléphone / tablette | **joystick** en bas à gauche pour marcher · **glisser** à droite pour regarder |

Il ne traverse ni les murs ni les meubles, monte les marches (jusqu'à 45 cm), passe les portes ; un **mini-plan**
montre sa position et sa direction ; des boutons mènent directement aux pièces.

Bouton **« 🚶 Visiter à pied (3D) »** : fiche du bien, fiche de la résidence, présentation au client (tablette),
Espace agence → Patrimoine, vitrine Luxury 360.

### La maquette : réelle, jamais fabriquée

Le cahier des charges interdit de fabriquer une maquette à partir de photos en la présentant comme exacte. La visite
demande donc une **maquette 3D réelle de l'intérieur**, au format **.glb**, à l'échelle (1 unité = 1 mètre) :

| Source | Comment obtenir le .glb |
|---|---|
| iPhone / iPad Pro avec LiDAR | application **Polycam** (ou équivalent) : scanner pièce par pièce → Export → **GLB** |
| Matterport / caméra 360° de relevé | export du modèle (OBJ / E57) → conversion en GLB (Blender, gratuit) |
| Architecte | SketchUp, Revit, ArchiCAD, Blender → export **glTF binaire (.glb)** |

Ajout : Espace agence → Biens → le bien → Médias → **Maquette 3D** (fichier .glb jusqu'à 50 Mo, ou lien https).

**Repères facultatifs** dans la maquette (noms d'objets, par exemple des objets vides dans Blender) :
- `depart` : là où le visiteur arrive (sinon : au centre de la maison) ;
- `piece_Salon`, `piece_Cuisine`, `piece_Chambre_1`… : un bouton par pièce pour s'y rendre.

Les **photos 360°** restent disponibles en complément (visite pièce par pièce, comme Street View).

## 2. Carte des infrastructures

- **Carte du site** : bouton 🏫 (à droite) → écoles, santé, marchés, commerces, transports, banques, lieux de culte,
  sécurité, administration, loisirs ; choix des catégories ; visible à partir du niveau de zoom du quartier.
- **Fiche d'un bien / d'une résidence** : « À proximité » → mini-carte avec le logement, le rayon de 1,5 km et chaque
  lieu, liste par catégorie avec la distance, alerte si le logement est en zone inondable ou non aedificandi.
- Chaque lieu indique sa **source**.

### Données : réelles

**OpenStreetMap** (licence ODbL, gratuite, attribution affichée) pour toute la Côte d'Ivoire, sur le serveur :

```bash
cd /opt/stacks/REZI && docker compose exec backend python importer_infrastructures.py
```

Quelques minutes ; relancer de temps en temps pour la mise à jour (aucun doublon, rien n'est supprimé).
Les agences peuvent ajouter leurs propres relevés (Espace agence → Carte → Importer une couche GeoJSON / KML),
visibles sur leurs biens.
