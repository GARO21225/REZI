// Gestion locative côté locataire : contrat API ↔ Dart et affichage de l'échéancier.
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:intl/date_symbol_data_local.dart';
import 'package:rezi_app/models/pro_models.dart';
import 'package:rezi_app/screens/locations_screen.dart';

// Forme exacte de GET /api/location/baux/{id} (backend/modules/location/routes.py).
final detail = {
  'id': 1,
  'reference': 'BL-2026-000001',
  'bien_id': 4,
  'organisation_id': 2,
  'bailleur_user_id': null,
  'bailleur_nom': 'Agence Lagune',
  'locataire_user_id': 7,
  'locataire_nom': 'Aya Kouassi',
  'locataire_telephone': null,
  'locataire_email': 'aya@x.ci',
  'loyer_mensuel': 120000,
  'charges_mensuelles': 15000,
  'devise': 'XOF',
  'depot_garantie': null,
  'date_debut': '2026-10-16',
  'date_fin': null,
  'jour_echeance': 5,
  'statut': 'actif',
  'motif_resiliation': null,
  'created_at': '2026-12-08T10:00:00Z',
  'bien': {'id': 4, 'reference': 'RZ-2026-000004', 'titre': 'Studio Marcory', 'adresse': null, 'ville': 'Abidjan'},
  'je_gere': false,
  'soldes': {
    'total_du': 335323,
    'total_paye': 65323,
    'impaye': 270000,
    'echeances_en_retard': 1,
    'montant_en_retard': 135000
  },
  'echeances': [
    {
      'id': 1,
      'periode': '2026-10-01',
      'debut': '2026-10-16',
      'fin': '2026-10-31',
      'date_limite': '2026-10-16',
      'loyer': 61935,
      'charges': 7742,
      'montant_du': 65323,
      'montant_paye': 65323,
      'reste': 0,
      'statut': 'payee',
      'quittance_numero': 'QT-2026-000001'
    },
    {
      'id': 2,
      'periode': '2026-11-01',
      'debut': '2026-11-01',
      'fin': '2026-11-30',
      'date_limite': '2026-11-05',
      'loyer': 120000,
      'charges': 15000,
      'montant_du': 135000,
      'montant_paye': 0,
      'reste': 135000,
      'statut': 'en_retard',
      'quittance_numero': null
    },
  ],
  'encaissements': [],
};

void main() {
  setUpAll(() => initializeDateFormatting('fr_FR'));

  test('Bail (GET /api/location/baux et /{id})', () {
    final b = Bail.fromJson(detail);
    expect(b.bienTitre, 'Studio Marcory');
    expect(b.impaye, 270000);
    expect(b.enRetard, 1);
    expect(b.echeances.first.quittanceNumero, 'QT-2026-000001');
    final resume = Bail.fromJson(
        {...detail, 'bien_titre': 'Studio Marcory', 'impaye': 0, 'echeances_en_retard': 0}..remove('soldes'));
    expect(resume.impaye, 0);
    expect(montantTexte(135000, 'XOF'), '135 000 FCFA');
    expect(montantTexte(12.5, 'EUR'), '12,50 EUR');
  });

  testWidgets('Le locataire voit ce qui reste à payer et ses quittances', (tester) async {
    FlutterSecureStorage.setMockInitialValues({'jwt_token': 'jeton-test'});
    final api = MockClient((req) async => req.url.path == '/api/location/baux/1'
        ? http.Response.bytes(utf8.encode(jsonEncode(detail)), 200)
        : http.Response('{}', 404));
    await http.runWithClient(() async {
      await tester.pumpWidget(const MaterialApp(home: BailScreen(id: 1)));
      await tester.pumpAndSettle();
    }, () => api);
    expect(find.text('Reste à payer : 270 000 FCFA'), findsOneWidget);
    expect(find.text('Novembre 2026'), findsOneWidget);
    expect(find.text('En retard'), findsOneWidget);
    expect(find.textContaining('Quittance QT-2026-000001'), findsOneWidget);
  });
}
