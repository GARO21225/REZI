import 'package:flutter/material.dart';
import '../services/api_service.dart';
import '../theme/rezi_theme.dart';
import 'password_screens.dart';
import 'proprietaire_screens.dart';
import 'login_screen.dart';
import 'dossiers_screen.dart';
import 'espace_pro_screen.dart';
import 'locations_screen.dart';
import 'verification_identite_screen.dart';

class ProfilScreen extends StatelessWidget {
  const ProfilScreen({super.key});

  Future<void> _supprimerCompte(BuildContext context, ApiService api) async {
    final mdp = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Supprimer définitivement votre compte ?'),
        content: Column(mainAxisSize: MainAxisSize.min, children: [
          const Text('Vos informations personnelles (nom, e-mail, téléphone, documents) sont effacées, vos annonces '
              'retirées et vos messages remplacés par « message supprimé ». Les réservations et paiements passés '
              'restent pour la comptabilité, sans votre nom.'),
          const SizedBox(height: 12),
          TextField(controller: mdp, obscureText: true, autofillHints: const [AutofillHints.password],
              decoration: const InputDecoration(hintText: 'Votre mot de passe')),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Garder mon compte')),
          TextButton(
            style: TextButton.styleFrom(foregroundColor: ReziTokens.danger),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Supprimer'),
          ),
        ],
      ),
    );
    if (ok != true || mdp.text.isEmpty || !context.mounted) return;
    try {
      await api.supprimerMonCompte(mdp.text);
      await api.logout();
      if (!context.mounted) return;
      Navigator.of(context).pushAndRemoveUntil(MaterialPageRoute(builder: (_) => const LoginScreen()), (route) => false);
    } catch (e) {
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.toString().replaceFirst('Exception: ', ''))));
    }
  }

  @override
  Widget build(BuildContext context) {
    final api = ApiService();
    return Scaffold(
      appBar: AppBar(title: const Text('Profil')),
      body: ListView(
        padding: const EdgeInsets.only(bottom: 100),
        children: [
          const SizedBox(height: 20),
          const Center(child: ReziAvatar(initials: 'U', size: 64)),
          const SizedBox(height: 24),
          ListTile(
            leading: const Icon(Icons.folder_shared_outlined),
            title: const Text('Mes dossiers (achat, vente, location)'),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => const MesDossiersScreen()),
            ),
          ),
          ListTile(
            leading: const Icon(Icons.key_outlined),
            title: const Text('Mes locations (loyers)'),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => const MesLocationsScreen()),
            ),
          ),
          ListTile(
            leading: const Icon(Icons.badge_outlined),
            title: const Text('Espace professionnel (agents)'),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => const EspaceProScreen()),
            ),
          ),
          const Divider(),
          ListTile(
            leading: const Icon(Icons.villa_outlined),
            title: const Text('Espace propriétaire'),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => const DemandeProprietaireScreen()),
            ),
          ),
          ListTile(
            leading: const Icon(Icons.add_home_outlined),
            title: const Text('Publier une résidence'),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => const CreerResidenceScreen()),
            ),
          ),
          ListTile(
            leading: const Icon(Icons.inbox_outlined),
            title: const Text('Réservations reçues'),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => const ReservationsProprietaireScreen()),
            ),
          ),
          const Divider(),
          ListTile(
            leading: const Icon(Icons.verified_user_outlined),
            title: const Text("Vérification d'identité"),
            subtitle: const Text('Pièce contrôlée par REZI, privée'),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => const VerificationIdentiteScreen()),
            ),
          ),
          ListTile(
            leading: const Icon(Icons.lock_outline),
            title: const Text('Changer le mot de passe'),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => const ChangerMotDePasseScreen()),
            ),
          ),
          const Divider(),
          ListTile(
            leading: const Icon(Icons.logout, color: ReziTokens.danger),
            title: const Text('Se déconnecter', style: TextStyle(color: ReziTokens.danger)),
            onTap: () async {
              await api.logout();
              if (!context.mounted) return;
              Navigator.of(context).pushAndRemoveUntil(
                MaterialPageRoute(builder: (_) => const LoginScreen()),
                (route) => false,
              );
            },
          ),
          // Droit à l'effacement : anonymisation côté serveur (réservations et paiements gardés sans nom)
          ListTile(
            leading: const Icon(Icons.delete_forever_outlined, color: ReziTokens.textMuted),
            title: const Text('Supprimer mon compte', style: TextStyle(color: ReziTokens.textMuted)),
            onTap: () => _supprimerCompte(context, api),
          ),
        ],
      ),
    );
  }
}
