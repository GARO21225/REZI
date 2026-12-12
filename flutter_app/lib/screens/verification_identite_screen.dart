import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import '../services/api_service.dart';
import '../theme/rezi_theme.dart';

/// Vérification d'identité : la pièce est envoyée au serveur REZI (espace privé) et contrôlée par un
/// administrateur, qui la valide ou la refuse avec un motif. Aucune analyse automatique.
class VerificationIdentiteScreen extends StatefulWidget {
  const VerificationIdentiteScreen({super.key});

  @override
  State<VerificationIdentiteScreen> createState() => _VerificationIdentiteScreenState();
}

class _VerificationIdentiteScreenState extends State<VerificationIdentiteScreen> {
  final _api = ApiService();
  late Future<Map<String, dynamic>> _etat;
  bool _envoi = false;

  @override
  void initState() {
    super.initState();
    _etat = _api.mesPieces();
  }

  Future<void> _envoyer(String type, ImageSource source) async {
    final photo = await ImagePicker().pickImage(source: source, maxWidth: 2000, maxHeight: 2000, imageQuality: 88);
    if (photo == null) return;
    setState(() => _envoi = true);
    try {
      final octets = await photo.readAsBytes();
      await _api.envoyerPiece(type, octets, photo.name.toLowerCase().endsWith('.png') ? 'piece.png' : 'piece.jpg');
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text("Pièce envoyée : l'équipe REZI la vérifie (vous serez prévenu)")));
      setState(() => _etat = _api.mesPieces());
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.toString().replaceFirst('Exception: ', ''))));
    } finally {
      if (mounted) setState(() => _envoi = false);
    }
  }

  Future<void> _choisirSource(String type) async {
    final source = await showModalBottomSheet<ImageSource>(
      context: context,
      builder: (ctx) => SafeArea(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          ListTile(leading: const Icon(Icons.photo_camera_outlined), title: const Text('Prendre une photo'),
              onTap: () => Navigator.pop(ctx, ImageSource.camera)),
          ListTile(leading: const Icon(Icons.photo_library_outlined), title: const Text('Choisir dans la galerie'),
              onTap: () => Navigator.pop(ctx, ImageSource.gallery)),
        ]),
      ),
    );
    if (source != null) await _envoyer(type, source);
  }

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: const Text("Vérification d'identité")),
      body: FutureBuilder<Map<String, dynamic>>(
        future: _etat,
        builder: (context, snap) {
          if (snap.connectionState == ConnectionState.waiting) return const Center(child: CircularProgressIndicator());
          if (snap.hasError) {
            return Center(child: Text(snap.error.toString().replaceFirst('Exception: ', ''), textAlign: TextAlign.center));
          }
          final e = snap.data!;
          final statut = e['statut'] as String? ?? 'aucune';
          final pieces = (e['pieces'] as Map?)?.cast<String, dynamic>() ?? {};
          final (couleur, texte) = switch (statut) {
            'verifiee' => (ReziTokens.success, '✓ Identité vérifiée'),
            'a_verifier' => (ReziTokens.accent, '⏳ Pièce en cours de vérification'),
            'refusee' => (ReziTokens.danger, '✗ Pièce refusée'),
            _ => (ReziTokens.textMuted, 'Identité non vérifiée'),
          };
          return ListView(padding: const EdgeInsets.all(20), children: [
            Container(
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(color: couleur.withValues(alpha: 0.12), borderRadius: BorderRadius.circular(ReziTokens.radiusMd)),
              child: Text(texte, style: TextStyle(color: couleur, fontWeight: FontWeight.w700)),
            ),
            if (statut == 'refusee' && e['motif'] != null) ...[
              const SizedBox(height: 8),
              Text('Motif : ${e['motif']}. Envoyez une nouvelle photo.', style: t.bodyMedium),
            ],
            const SizedBox(height: 16),
            Text("Photographiez votre CNI, votre passeport ou votre carte de séjour, bien à plat et lisible. "
                "La photo est privée : seuls vous et les administrateurs de REZI pouvez la voir.", style: t.bodyMedium),
            const SizedBox(height: 20),
            for (final (type, libelle) in const [
              ('carte_identite', "Pièce d'identité"),
              ('justificatif_domicile', 'Justificatif de domicile (facultatif)'),
            ])
              Card(
                child: ListTile(
                  leading: Icon(pieces[type] == true ? Icons.check_circle : Icons.badge_outlined,
                      color: pieces[type] == true ? ReziTokens.success : ReziTokens.textMuted),
                  title: Text(libelle),
                  subtitle: Text(pieces[type] == true ? 'Envoyée' : 'Non envoyée'),
                  trailing: TextButton(
                    onPressed: _envoi ? null : () => _choisirSource(type),
                    child: Text(pieces[type] == true ? 'Remplacer' : 'Envoyer'),
                  ),
                ),
              ),
            if (_envoi) const Padding(padding: EdgeInsets.all(16), child: Center(child: CircularProgressIndicator())),
          ]);
        },
      ),
    );
  }
}
