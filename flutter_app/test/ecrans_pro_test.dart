// Parcours des écrans professionnels avec une API simulée (http.runWithClient) :
// vérifie ce que l'écran affiche ET la forme exacte des requêtes envoyées au backend.
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:intl/date_symbol_data_local.dart';
import 'package:rezi_app/screens/dossiers_screen.dart';
import 'package:rezi_app/screens/espace_pro_screen.dart';

typedef Appel = ({String methode, String chemin, Map<String, dynamic>? corps});

/// Faux backend : [routes] associe « MÉTHODE /chemin » à une réponse JSON.
MockClient fauxBackend(Map<String, Object> routes, List<Appel> appels) => MockClient((req) async {
      final chemin = req.url.path.replaceFirst(RegExp(r'^/api'), '');
      final corps = req.body.isEmpty ? null : jsonDecode(req.body) as Map<String, dynamic>;
      appels.add((methode: req.method, chemin: chemin, corps: corps));
      expect(req.headers['Authorization'], 'Bearer jeton-test');
      final r = routes['${req.method} $chemin'];
      if (r == null) return http.Response(jsonEncode({'detail': 'route inconnue $chemin'}), 404);
      return http.Response.bytes(utf8.encode(jsonEncode(r)), 200, headers: {'content-type': 'application/json'});
    });

Future<void> lancer(WidgetTester tester, Widget ecran, MockClient client) async {
  await http.runWithClient(() async {
    await tester.pumpWidget(MaterialApp(home: ecran));
    await tester.pumpAndSettle();
  }, () => client);
}

void main() {
  setUpAll(() => initializeDateFormatting('fr_FR'));
  setUp(() => FlutterSecureStorage.setMockInitialValues({'jwt_token': 'jeton-test'}));

  final demain = DateTime.now().add(const Duration(days: 1));
  final rdv = {
    'id': 2,
    'client_id': 9,
    'type': 'visite',
    'debut': DateTime(demain.year, demain.month, demain.day, 10).toUtc().toIso8601String(),
    'fin': null,
    'lieu': 'Cocody Riviera',
    'bien_id': 12,
    'opportunite_id': null,
    'agent_id': 4,
    'statut': 'planifie',
    'compte_rendu': null,
    'interet_client': null,
  };
  final client = {
    'id': 9,
    'organisation_id': 3,
    'types': ['prospect'],
    'nom': 'Kouassi',
    'prenom': 'Aya',
    'telephone': '0700000000'
  };
  final lead = {
    'id': 5,
    'client_id': 9,
    'organisation_id': 3,
    'statut': 'nouveau',
    'source': 'terrain',
    'message': 'F4'
  };

  testWidgets('Espace pro : agenda, compte rendu de visite et nouveau prospect', (tester) async {
    final appels = <Appel>[];
    final api = fauxBackend({
      'GET /organisations/': [
        {'id': 3, 'nom': 'Agence Plateau', 'type': 'agence', 'actif': true, 'mon_role': 'agent'}
      ],
      'GET /crm/3/rendez-vous': [rdv],
      'GET /crm/3/clients': [client],
      'GET /crm/3/leads': [lead],
      'POST /crm/3/rendez-vous/2/compte-rendu': {...rdv, 'statut': 'realise'},
      'POST /crm/3/clients': {...client, 'id': 10},
      'POST /crm/3/leads': {...lead, 'id': 6, 'client_id': 10},
    }, appels);

    await http.runWithClient(() async {
      await tester.pumpWidget(const MaterialApp(home: EspaceProScreen()));
      await tester.pumpAndSettle();

      // Agenda : la visite de demain, avec le nom du client (lu dans la liste des clients).
      expect(find.text('Agence Plateau'), findsOneWidget);
      expect(find.textContaining('Visite · Aya Kouassi'), findsOneWidget);

      // Compte rendu : réalisé, intérêt fort, notes.
      await tester.tap(find.textContaining('Visite · Aya Kouassi'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Fort'));
      await tester.enterText(find.byType(TextField).last, 'Souhaite une 2e visite');
      await tester.tap(find.text('Enregistrer'));
      await tester.pumpAndSettle();
      final cr = appels.firstWhere((a) => a.chemin == '/crm/3/rendez-vous/2/compte-rendu');
      expect(cr.corps, {'statut': 'realise', 'compte_rendu': 'Souhaite une 2e visite', 'interet_client': 'fort'});

      // Prospects : création depuis le terrain (fiche client puis prospect).
      await tester.tap(find.text('Prospects'));
      await tester.pumpAndSettle();
      expect(find.text('Aya Kouassi'), findsOneWidget);
      await tester.tap(find.text('Prospect'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Enregistrer'));
      await tester.pump();
      expect(find.text('Nom obligatoire'), findsOneWidget);
      await tester.enterText(find.widgetWithText(TextFormField, 'Nom *'), 'Traoré');
      await tester.enterText(find.widgetWithText(TextFormField, 'Téléphone'), '0102030405');
      await tester.tap(find.text('Enregistrer'));
      await tester.pumpAndSettle();
    }, () => api);

    final creation = appels.firstWhere((a) => a.methode == 'POST' && a.chemin == '/crm/3/clients');
    expect(creation.corps!['nom'], 'Traoré');
    expect(creation.corps!['types'], ['prospect']);
    expect(creation.corps!['telephone'], '0102030405');
    expect(creation.corps!['source'], 'terrain');
    final prospect = appels.firstWhere((a) => a.methode == 'POST' && a.chemin == '/crm/3/leads');
    expect(prospect.corps!['client_id'], 10);
  });

  testWidgets('Espace pro sans agence : message explicatif', (tester) async {
    await lancer(tester, const EspaceProScreen(), fauxBackend({'GET /organisations/': []}, []));
    expect(find.textContaining('membre d\'aucune agence'), findsOneWidget);
  });

  testWidgets('Dossier : seule l\'étape en cours de MON rôle est validable', (tester) async {
    final appels = <Appel>[];
    Map<String, dynamic> dossier(String statutEtape2, bool valider) => {
          'id': 1,
          'reference': 'TX-2026-000001',
          'statut': 'en_cours',
          'montant': 45000000,
          'devise': 'XOF',
          'bien': {'id': 12, 'reference': 'RZ-2026-000012', 'titre': 'Villa Riviera'},
          'mes_roles': ['acheteur'],
          'progression_pct': statutEtape2 == 'validee' ? 15 : 8,
          'etapes': [
            {
              'ordre': 1,
              'code': 'prise_contact',
              'libelle': 'Prise de contact',
              'validateur': 'agence',
              'documents_requis': [],
              'facultative': false,
              'statut': 'validee',
              'je_peux_valider': false
            },
            {
              'ordre': 2,
              'code': 'interet',
              'libelle': 'Manifestation d\'intérêt',
              'validateur': 'acheteur',
              'documents_requis': [],
              'facultative': false,
              'statut': statutEtape2,
              'je_peux_valider': valider
            },
            {
              'ordre': 3,
              'code': 'offre',
              'libelle': 'Offre d\'achat',
              'validateur': 'acheteur',
              'documents_requis': [],
              'facultative': false,
              'statut': 'a_venir',
              'je_peux_valider': false
            },
          ],
          'participants': [
            {'role': 'acheteur', 'nom': 'Aya Kouassi'}
          ],
          'documents': [],
          'taches': [],
        };
    final api = fauxBackend({
      'GET /transactions/1': dossier('en_cours', true),
      'GET /transactions/1/messages': [
        {
          'id': 1,
          'systeme': true,
          'auteur_id': null,
          'auteur': 'REZI',
          'contenu': 'Dossier ouvert',
          'date': '2026-12-08T10:00:00Z'
        }
      ],
      'POST /transactions/1/etapes/interet/valider': dossier('validee', false),
    }, appels);

    await http.runWithClient(() async {
      await tester.pumpWidget(const MaterialApp(home: DossierScreen(id: 1, reference: 'TX-2026-000001')));
      await tester.pumpAndSettle();
      expect(find.text('Villa Riviera'), findsOneWidget);
      expect(find.text('Valider cette étape'), findsOneWidget); // une seule : l'étape en cours de l'acheteur
      await tester.tap(find.text('Valider cette étape'));
      await tester.pumpAndSettle();
      await tester.tap(find.widgetWithText(FilledButton, 'Valider'));
      await tester.pumpAndSettle();
      expect(find.text('Valider cette étape'), findsNothing);
      expect(find.text('15 %'), findsOneWidget);

      await tester.tap(find.text('Discussion'));
      await tester.pumpAndSettle();
      expect(find.text('Dossier ouvert'), findsOneWidget);
    }, () => api);

    expect(
        appels.where((a) => a.chemin == '/transactions/1/etapes/interet/valider').single.corps, {'commentaire': null});
  });
}
