import 'package:flutter/material.dart';
import '../services/api_service.dart';
import '../theme/rezi_theme.dart';

class MotDePasseOublieScreen extends StatefulWidget {
  const MotDePasseOublieScreen({super.key});

  @override
  State<MotDePasseOublieScreen> createState() => _MotDePasseOublieScreenState();
}

class _MotDePasseOublieScreenState extends State<MotDePasseOublieScreen> {
  final _api = ApiService();
  final _email = TextEditingController();
  final _code = TextEditingController();
  final _nouveau = TextEditingController();
  bool _loading = false;
  bool _codeEnvoye = false;
  String? _error;

  String _message(Object e) => e.toString().replaceFirst('Exception: ', '');

  // Étape 1 : un code est envoyé ; le mot de passe actuel ne change pas.
  Future<void> _envoyer() async {
    if (_email.text.trim().isEmpty) {
      setState(() => _error = 'Email requis.');
      return;
    }
    setState(() { _loading = true; _error = null; });
    try {
      await _api.motDePasseOublie(_email.text.trim());
      setState(() => _codeEnvoye = true);
    } catch (e) {
      setState(() => _error = _message(e));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  // Étape 2 : code + nouveau mot de passe.
  Future<void> _valider() async {
    if (_code.text.trim().isEmpty || _nouveau.text.length < 6) {
      setState(() => _error = 'Code et nouveau mot de passe (6 caractères minimum) requis.');
      return;
    }
    setState(() { _loading = true; _error = null; });
    try {
      await _api.reinitialiserMotDePasse(_email.text.trim(), _code.text.trim(), _nouveau.text);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Mot de passe modifié. Vous pouvez vous connecter.')),
      );
      Navigator.of(context).pop();
    } catch (e) {
      setState(() => _error = _message(e));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Mot de passe oublié')),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 380),
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text('Réinitialiser le mot de passe', style: Theme.of(context).textTheme.titleLarge),
                const SizedBox(height: 16),
                TextField(
                  controller: _email,
                  enabled: !_codeEnvoye,
                  keyboardType: TextInputType.emailAddress,
                  decoration: const InputDecoration(hintText: 'Votre email'),
                ),
                if (_codeEnvoye) ...[
                  const SizedBox(height: 12),
                  const Text(
                    'Si un compte existe pour cet email, un code vient d\'y être envoyé. '
                    'Votre mot de passe actuel reste valable tant que le code n\'est pas utilisé.',
                    style: TextStyle(fontSize: 12),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: _code,
                    keyboardType: TextInputType.number,
                    maxLength: 6,
                    decoration: const InputDecoration(hintText: 'Code reçu (6 chiffres)'),
                  ),
                  TextField(
                    controller: _nouveau,
                    obscureText: true,
                    decoration: const InputDecoration(hintText: 'Nouveau mot de passe'),
                  ),
                ],
                if (_error != null) ...[
                  const SizedBox(height: 12),
                  Text(_error!, style: const TextStyle(color: ReziTokens.danger, fontSize: 12)),
                ],
                const SizedBox(height: 20),
                SizedBox(
                  width: double.infinity,
                  child: _loading
                      ? const Center(child: CircularProgressIndicator())
                      : ReziPrimaryButton(
                          label: _codeEnvoye ? 'Changer mon mot de passe' : 'Recevoir un code',
                          onPressed: _codeEnvoye ? _valider : _envoyer,
                        ),
                ),
                if (_codeEnvoye)
                  TextButton(onPressed: _loading ? null : _envoyer, child: const Text('Renvoyer un code')),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class ChangerMotDePasseScreen extends StatefulWidget {
  const ChangerMotDePasseScreen({super.key});

  @override
  State<ChangerMotDePasseScreen> createState() => _ChangerMotDePasseScreenState();
}

class _ChangerMotDePasseScreenState extends State<ChangerMotDePasseScreen> {
  final _api = ApiService();
  final _ancien = TextEditingController();
  final _nouveau = TextEditingController();
  bool _loading = false;
  String? _error;
  String? _succes;

  Future<void> _valider() async {
    if (_nouveau.text.length < 6) {
      setState(() => _error = 'Le nouveau mot de passe doit faire au moins 6 caractères.');
      return;
    }
    setState(() { _loading = true; _error = null; _succes = null; });
    try {
      await _api.changerMotDePasse(_ancien.text, _nouveau.text);
      setState(() => _succes = 'Mot de passe modifié avec succès.');
    } catch (e) {
      setState(() => _error = '$e');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Changer le mot de passe')),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 380),
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(controller: _ancien, obscureText: true,
                    decoration: const InputDecoration(hintText: 'Ancien mot de passe')),
                const SizedBox(height: 10),
                TextField(controller: _nouveau, obscureText: true,
                    decoration: const InputDecoration(hintText: 'Nouveau mot de passe')),
                if (_error != null) ...[
                  const SizedBox(height: 12),
                  Text(_error!, style: const TextStyle(color: ReziTokens.danger, fontSize: 12)),
                ],
                if (_succes != null) ...[
                  const SizedBox(height: 12),
                  Text(_succes!, style: const TextStyle(color: ReziTokens.success, fontSize: 12)),
                ],
                const SizedBox(height: 20),
                SizedBox(
                  width: double.infinity,
                  child: _loading
                      ? const Center(child: CircularProgressIndicator())
                      : ReziPrimaryButton(label: 'Valider', onPressed: _valider),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
