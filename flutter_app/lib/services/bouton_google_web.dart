import 'package:flutter/widgets.dart';
import 'package:google_sign_in_web/web_only.dart' as web;

/// Bouton officiel « Continuer avec Google » (web : seule façon d'obtenir le jeton d'identité).
Widget boutonGoogleWeb() => SizedBox(height: 44, child: web.renderButton());
