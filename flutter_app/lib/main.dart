import 'package:flutter/material.dart';
import 'package:intl/date_symbol_data_local.dart';
import 'theme/rezi_theme.dart';
import 'screens/splash_screen.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  // Noms des jours et des mois en français (agenda de l'espace professionnel).
  await initializeDateFormatting('fr_FR');
  // Plus de Firebase : la connexion Google / Apple passe directement par le serveur REZI
  // (services/social_auth_service.dart). Son initialisation (avec des clés « à remplacer ») bloquait
  // le démarrage quand les scripts Firebase n'étaient pas joignables.
  runApp(const ReziApp());
}

class ReziApp extends StatelessWidget {
  const ReziApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'REZI',
      debugShowCheckedModeBanner: false,
      theme: ReziTheme.light,
      themeMode: ThemeMode.light,
      home: const SplashScreen(),
    );
  }
}
