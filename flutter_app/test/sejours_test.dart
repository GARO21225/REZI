// Nouveautés « séjours » de l'application : lecture des réponses RÉELLES de l'API
// (mêmes champs que le site) et carte d'annonce façon plateformes de réservation.
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:rezi_app/models/extra_models.dart';
import 'package:rezi_app/models/residence.dart';
import 'package:rezi_app/widgets/residence_card.dart';

Map<String, dynamic> _residence({int nbAvis = 0, bool instant = false}) => {
      'id': 7, 'titre': 'Villa Assinie', 'type': 'villa', 'prix': '40000.00', 'devise': 'XOF',
      'latitude': 5.13, 'longitude': -3.3, 'photos': [], 'disponible': true, 'note': 4.8, 'nb_avis': nbAvis,
      'ville': 'Assinie', 'quartier': 'Mafia', 'capacite': 4, 'nb_chambres': 2,
      'reservation_instantanee': instant, 'frais_menage': 5000, 'sejour_min_nuits': 2,
      'reduction_semaine_pct': 10, 'reduction_mois_pct': 0, 'heure_arrivee': '15:00', 'heure_depart': '11:00',
      'conditions_annulation': "Remboursement intégral jusqu'à 5 jours avant l'arrivée ; ensuite, 50 %.",
      'regles': 'Pas de fête.', 'proprietaire_id': 3,
    };

void main() {
  test('Résidence : champs de séjour du serveur (prix en texte décimal accepté)', () {
    final r = Residence.fromJson(_residence(instant: true));
    expect(r.prix, 40000);
    expect(r.lieu, 'Mafia, Assinie');
    expect(r.reservationInstantanee, isTrue);
    expect(r.fraisMenage, 5000);
    expect(r.sejourMinNuits, 2);
    expect(r.reductionSemainePct, 10);
    expect(r.heureArrivee, '15:00');
    expect(r.conditionsAnnulation, contains('5 jours'));
  });

  test('Devis : détail calculé par le serveur', () {
    final d = Devis.fromJson({
      'nuits': 7, 'prix_par_nuit': 40000, 'sous_total': 280000, 'reduction_pct': 10,
      'reduction_libelle': 'Réduction à la semaine', 'reduction': 28000, 'frais_menage': 5000, 'total': 257000,
      'devise': 'XOF', 'disponible': true, 'reservation_instantanee': true,
    });
    expect(d.total, 257000);
    expect(d.reduction, 28000);
    expect(d.instantanee, isTrue);
  });

  test('Réservation : devis figé, remboursable et annulabilité', () {
    final demain = DateTime.now().add(const Duration(days: 10));
    final r = Reservation.fromJson({
      'id': 1, 'residence_id': 7, 'residence_titre': 'Villa', 'date_debut': demain.toIso8601String(),
      'date_fin': demain.add(const Duration(days: 3)).toIso8601String(), 'prix_total': '125000.00',
      'statut': 'confirmee', 'nb_personnes': 2, 'detail_prix': {'nuits': 3, 'reduction': 0, 'frais_menage': 5000},
      'montant_remboursable': null,
    });
    expect(r.montant, 125000);
    expect(r.nbPersonnes, 2);
    expect(r.annulable, isTrue);
    expect(r.detailPrix!['frais_menage'], 5000);
  });

  test('Lieu recherché : rayon selon le type de lieu', () {
    expect(LieuRecherche.fromJson({'nom': 'Cocody', 'type': 'commune', 'lat': 5.3, 'lng': -3.9}).rayonKm, 12);
    expect(LieuRecherche.fromJson({'nom': 'Riviera', 'type': 'quartier', 'lat': 5.3, 'lng': -3.9}).rayonKm, 4);
    expect(LieuRecherche.fromJson({'nom': 'CHU', 'type': 'poi', 'lat': 5.3, 'lng': -3.9}).rayonKm, 2);
  });

  Future<void> afficher(WidgetTester t, Widget w) =>
      t.pumpWidget(MaterialApp(home: Scaffold(body: SingleChildScrollView(child: SizedBox(width: 360, child: w)))));

  testWidgets('Carte : « Nouveau » sans avis, total du séjour, étiquette instantanée', (t) async {
    await afficher(t, ResidenceCard(residence: Residence.fromJson(_residence(instant: true)), onTap: () {}, nuits: 3));
    expect(find.text('Nouveau'), findsOneWidget);
    expect(find.textContaining('120 000 FCFA pour 3 nuits', findRichText: true), findsOneWidget);
    expect(find.text('Instantanée'), findsOneWidget);
    expect(find.text('Villa · 4 voyageurs · 2 ch.'), findsOneWidget);
  });

  testWidgets('Carte : note et nombre d\'avis quand il y en a', (t) async {
    await afficher(t, ResidenceCard(residence: Residence.fromJson(_residence(nbAvis: 12)), onTap: () {}));
    expect(find.text('★ 4,8 (12)'), findsOneWidget);
    expect(find.text('Nouveau'), findsNothing);
  });
}
