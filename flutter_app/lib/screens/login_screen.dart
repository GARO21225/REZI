import 'dart:async';

import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';
import '../services/api_service.dart';
import '../services/social_auth_service.dart';
import '../services/bouton_google_stub.dart'
    if (dart.library.js_interop) '../services/bouton_google_web.dart';
import '../theme/rezi_theme.dart';
import 'main_shell.dart';
import 'register_screen.dart';
import 'password_screens.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _api = ApiService();
  final _social = SocialAuthService.instance;
  StreamSubscription? _abonnementGoogle;
  bool _socialPret = false;
  final _email = TextEditingController();
  final _password = TextEditingController();
  bool _loading = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _social.preparer().then((_) {
      if (!mounted) return;
      if (kIsWeb) {
        // Web : le bouton officiel Google ouvre la fenêtre ; on reçoit ici le compte choisi.
        _abonnementGoogle = _social.comptesGoogle.listen((compte) {
          if (compte != null) _connexionSociale(() => _social.echangerCompteGoogle(compte), 'Google');
        });
      }
      setState(() => _socialPret = true);
    });
  }

  @override
  void dispose() {
    _abonnementGoogle?.cancel();
    _email.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    setState(() { _loading = true; _error = null; });
    try {
      await _api.login(_email.text.trim(), _password.text);
      if (!mounted) return;
      Navigator.of(context).pushReplacement(
        MaterialPageRoute(builder: (_) => const MainShell()),
      );
    } catch (e) {
      setState(() => _error = 'Connexion échouée. Vérifiez vos identifiants.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _connexionSociale(Future<String> Function() action, String nom) async {
    setState(() { _loading = true; _error = null; });
    try {
      await action();
      if (!mounted) return;
      Navigator.of(context).pushReplacement(
        MaterialPageRoute(builder: (_) => const MainShell()),
      );
    } catch (e) {
      final detail = e.toString().replaceFirst('Exception: ', '');
      setState(() => _error = detail.contains('annulée') ? null : 'Connexion $nom échouée : $detail');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 380),
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const ReziLogoBadge(size: 56),
                const SizedBox(height: 16),
                Text('Connexion', style: Theme.of(context).textTheme.displayMedium),
                const SizedBox(height: 24),
                TextField(
                  controller: _email,
                  keyboardType: TextInputType.emailAddress,
                  decoration: const InputDecoration(hintText: 'Email', prefixIcon: Icon(Icons.mail_outline)),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _password,
                  obscureText: true,
                  decoration: const InputDecoration(hintText: 'Mot de passe', prefixIcon: Icon(Icons.lock_outline)),
                ),
                if (_error != null) ...[
                  const SizedBox(height: 12),
                  Text(_error!, style: const TextStyle(color: ReziTokens.danger, fontSize: 12)),
                ],
                const SizedBox(height: 20),
                SizedBox(
                  width: double.infinity,
                  child: _loading
                      ? const Center(child: CircularProgressIndicator())
                      : ReziPrimaryButton(label: 'Se connecter', fullWidth: true, onPressed: _submit),
                ),
                if (_socialPret && (_social.googleDisponible || _social.appleDisponible)) ...[
                  const SizedBox(height: 20),
                  Row(
                    children: [
                      Expanded(child: Divider(color: ReziTokens.border)),
                      Padding(
                        padding: const EdgeInsets.symmetric(horizontal: 10),
                        child: Text('ou', style: Theme.of(context).textTheme.bodyMedium),
                      ),
                      Expanded(child: Divider(color: ReziTokens.border)),
                    ],
                  ),
                  const SizedBox(height: 16),
                  // ── Connexion avec Google / Apple (affichée seulement si le serveur est configuré) ──
                  if (_social.googleDisponible)
                    kIsWeb
                        ? Center(child: boutonGoogleWeb())
                        : SizedBox(
                            width: double.infinity,
                            child: OutlinedButton.icon(
                              onPressed: _loading ? null : () => _connexionSociale(_social.signInWithGoogle, 'Google'),
                              icon: const Icon(Icons.g_mobiledata_rounded, size: 24, color: ReziTokens.text),
                              label: const Text('Continuer avec Google'),
                            ),
                          ),
                  if (_social.appleDisponible) ...[
                    const SizedBox(height: 10),
                    SizedBox(
                      width: double.infinity,
                      child: OutlinedButton.icon(
                        onPressed: _loading ? null : () => _connexionSociale(_social.signInWithApple, 'Apple'),
                        icon: const Icon(Icons.apple_rounded, size: 22, color: ReziTokens.text),
                        label: const Text('Continuer avec Apple'),
                      ),
                    ),
                  ],
                ],
                const SizedBox(height: 16),
                TextButton(
                  onPressed: () => Navigator.of(context).push(
                    MaterialPageRoute(builder: (_) => const RegisterScreen()),
                  ),
                  child: const Text('Créer un compte'),
                ),
                TextButton(
                  onPressed: () => Navigator.of(context).push(
                    MaterialPageRoute(builder: (_) => const MotDePasseOublieScreen()),
                  ),
                  child: const Text('Mot de passe oublié ?'),
                ),
                TextButton(
                  onPressed: () => Navigator.of(context).pushReplacement(
                    MaterialPageRoute(builder: (_) => const MainShell()),
                  ),
                  child: const Text('Continuer sans se connecter'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
