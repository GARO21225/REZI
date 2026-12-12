import 'dart:async';

import 'package:flutter/foundation.dart' show kIsWeb, defaultTargetPlatform, TargetPlatform;
import 'package:google_sign_in/google_sign_in.dart';
import 'package:sign_in_with_apple/sign_in_with_apple.dart';

import 'api_service.dart';

/// Connexion avec Google / Apple, sans service intermédiaire.
///
/// L'application obtient un jeton d'identité signé par Google ou Apple et l'envoie au serveur
/// REZI (/auth/google, /auth/apple), qui vérifie la signature, le destinataire et l'email
/// avant d'ouvrir la session. Les identifiants clients (publics) viennent du serveur :
/// tant qu'ils ne sont pas configurés, les boutons ne s'affichent pas.
class SocialAuthService {
  SocialAuthService._();
  static final SocialAuthService instance = SocialAuthService._();

  final ApiService _api = ApiService();
  String? googleClientId;
  String? appleClientId;
  GoogleSignIn? _google;
  bool _pret = false;

  /// Apple n'est proposé que là où la connexion native existe (iPhone, iPad, Mac).
  bool get appleDisponible =>
      appleClientId != null &&
      !kIsWeb &&
      (defaultTargetPlatform == TargetPlatform.iOS || defaultTargetPlatform == TargetPlatform.macOS);

  bool get googleDisponible => googleClientId != null;

  GoogleSignIn? get google => _google;

  Future<void> preparer() async {
    if (_pret) return;
    try {
      final f = await _api.fournisseursConnexion();
      googleClientId = f['google'];
      appleClientId = f['apple'];
    } catch (_) {
      return; // serveur injoignable : boutons masqués, nouvel essai au prochain affichage
    }
    if (googleClientId != null) {
      // Web : identifiant du site ; Android / iOS : même identifiant « Web » comme destinataire du jeton.
      _google = kIsWeb
          ? GoogleSignIn(clientId: googleClientId, scopes: const ['email', 'profile'])
          : GoogleSignIn(serverClientId: googleClientId, scopes: const ['email', 'profile']);
    }
    _pret = true;
  }

  /// Sur le web, le bouton officiel de Google déclenche la connexion : on écoute son résultat.
  Stream<GoogleSignInAccount?> get comptesGoogle =>
      _google?.onCurrentUserChanged ?? const Stream<GoogleSignInAccount?>.empty();

  Future<String> echangerCompteGoogle(GoogleSignInAccount compte) async {
    final auth = await compte.authentication;
    final idToken = auth.idToken;
    if (idToken == null) throw Exception('Google n\'a pas fourni de jeton d\'identité');
    return _api.socialLogin('google', idToken);
  }

  /// Android / iOS : fenêtre de choix du compte Google.
  Future<String> signInWithGoogle() async {
    await preparer();
    final g = _google;
    if (g == null) throw Exception('La connexion Google n\'est pas activée');
    final compte = await g.signIn();
    if (compte == null) throw Exception('Connexion annulée');
    return echangerCompteGoogle(compte);
  }

  Future<String> signInWithApple() async {
    await preparer();
    if (!appleDisponible) throw Exception('La connexion Apple n\'est pas disponible sur cet appareil');
    final cred = await SignInWithApple.getAppleIDCredential(
      scopes: [AppleIDAuthorizationScopes.email, AppleIDAuthorizationScopes.fullName],
    );
    final jeton = cred.identityToken;
    if (jeton == null) throw Exception('Apple n\'a pas fourni de jeton d\'identité');
    // Apple ne transmet le nom qu'à la toute première connexion.
    return _api.socialLogin('apple', jeton, prenom: cred.givenName, nom: cred.familyName);
  }
}
