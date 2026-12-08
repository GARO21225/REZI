// Photos de biens prises depuis l'app : adresse des fichiers, contrat du bien, envoi multipart.
import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:image_picker_platform_interface/image_picker_platform_interface.dart';
import 'package:rezi_app/models/pro_models.dart';
import 'package:rezi_app/models/residence.dart';
import 'package:rezi_app/screens/photos_bien_screen.dart';
import 'package:rezi_app/services/api_service.dart';

/// Appareil photo simulé : renvoie une image JPEG minimale.
class FauxAppareil extends ImagePickerPlatform {
  int appels = 0;
  @override
  Future<XFile?> getImageFromSource(
      {required ImageSource source, ImagePickerOptions options = const ImagePickerOptions()}) async {
    appels++;
    expect(source, ImageSource.camera);
    expect(options.maxWidth, 2048); // compressée avant l'envoi
    return XFile.fromData(Uint8List.fromList([0xFF, 0xD8, 0xFF, 0xE0, 1, 2, 3]),
        name: 'IMG_0001.jpg', mimeType: 'image/jpeg');
  }
}

void main() {
  test('Adresse absolue des fichiers servis par l\'API', () {
    final origine = Uri.parse(ApiService.baseUrl);
    expect(urlAbsolue('/uploads/photos/a.jpg'), '${origine.scheme}://${origine.authority}/uploads/photos/a.jpg');
    expect(urlAbsolue('https://cdn.example/x.jpg'), 'https://cdn.example/x.jpg');
    expect(urlAbsolue(''), '');
    final r = Residence.fromJson({
      'id': 1,
      'titre': 'T',
      'photos': ['/uploads/photos/b.png'],
      'prix': 1,
      'type': 'studio'
    });
    expect(r.photos.single, startsWith('http'));
  });

  test('Bien géré (GET /api/biens/?mes_biens=true)', () {
    final b = BienPro.fromJson({
      'id': 4,
      'reference': 'RZ-2026-000004',
      'titre': 'Studio Marcory',
      'statut': 'brouillon',
      'mode': 'location',
      'ville': 'Abidjan',
      'peut_modifier': true,
      'medias': [
        {'id': 1, 'type': 'photo', 'url': '/uploads/photos/a.jpg', 'titre': null, 'piece': 'salon', 'ordre': 1},
        {'id': 2, 'type': 'plan', 'url': '/uploads/photos/plan.pdf', 'titre': null, 'piece': null, 'ordre': 2},
      ],
    }, urlAbsolue);
    expect(b.photos, [urlAbsolue('/uploads/photos/a.jpg')]); // le plan n'est pas une photo
    expect(b.peutModifier, isTrue);
  });

  testWidgets('Photo prise sur le terrain : envoyée avec sa pièce, puis affichée', (tester) async {
    FlutterSecureStorage.setMockInitialValues({'jwt_token': 'jeton-test'});
    final appareil = FauxAppareil();
    ImagePickerPlatform.instance = appareil;
    String? corpsEnvoye;
    var photos = <Map<String, dynamic>>[];
    final api = MockClient((req) async {
      expect(req.headers['Authorization'], 'Bearer jeton-test');
      if (req.method == 'POST' && req.url.path == '/api/biens/4/medias') {
        corpsEnvoye = latin1.decode(req.bodyBytes);
        photos = [
          {'id': 9, 'type': 'photo', 'url': '/uploads/photos/recu.jpg', 'piece': 'salon', 'ordre': 1}
        ];
        return http.Response(jsonEncode(photos.first), 200);
      }
      if (req.method == 'GET' && req.url.path == '/api/biens/4') {
        return http.Response(
            jsonEncode({
              'id': 4,
              'reference': 'RZ-2026-000004',
              'titre': 'Studio Marcory',
              'statut': 'brouillon',
              'mode': 'location',
              'peut_modifier': true,
              'medias': photos
            }),
            200);
      }
      return http.Response('{"detail":"inconnu"}', 404);
    });

    await http.runWithClient(() async {
      final bien = BienPro(
          id: 4,
          reference: 'RZ-2026-000004',
          titre: 'Studio Marcory',
          statut: 'brouillon',
          mode: 'location',
          peutModifier: true,
          photos: const []);
      await tester.pumpWidget(MaterialApp(home: PhotosBienScreen(bien: bien)));
      expect(find.text('Aucune photo pour le moment.'), findsOneWidget);
      await tester.tap(find.text('Salon'));
      await tester.tap(find.text('Prendre une photo'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 100));
    }, () => api);
    await tester.pump();

    expect(appareil.appels, 1);
    expect(corpsEnvoye, contains('name="type"\r\n\r\nphoto'));
    expect(corpsEnvoye, contains('name="piece"\r\n\r\nsalon'));
    expect(corpsEnvoye, matches(RegExp(r'name="fichier"; filename="[^"]+\.jpg"')));
    expect(find.text('1 photo ajoutée'), findsOneWidget);
    expect(find.text('Aucune photo pour le moment.'), findsNothing);
  });
}
