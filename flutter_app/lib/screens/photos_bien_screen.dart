import 'dart:typed_data';

import 'package:cached_network_image/cached_network_image.dart';
import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import '../models/pro_models.dart';
import '../services/api_service.dart';
import '../theme/rezi_theme.dart';

/// Liste des biens de l'agence (onglet « Biens » de l'espace professionnel).
class BiensProListe extends StatefulWidget {
  final Organisation org;
  const BiensProListe({super.key, required this.org});

  @override
  State<BiensProListe> createState() => _BiensProListeState();
}

class _BiensProListeState extends State<BiensProListe> with AutomaticKeepAliveClientMixin {
  final _api = ApiService();
  late Future<List<BienPro>> _future = _api.biensGeres(widget.org.id);

  @override
  bool get wantKeepAlive => true;

  Future<void> _recharger() async {
    setState(() {
      _future = _api.biensGeres(widget.org.id);
    });
    await _future;
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    return FutureBuilder<List<BienPro>>(
      future: _future,
      builder: (context, snap) {
        if (snap.connectionState == ConnectionState.waiting) {
          return const Center(child: CircularProgressIndicator());
        }
        if (snap.hasError) {
          return Center(child: Text(snap.error.toString().replaceFirst('Exception: ', '')));
        }
        final biens = snap.data ?? [];
        return RefreshIndicator(
          onRefresh: _recharger,
          child: biens.isEmpty
              ? ListView(
                  children: const [
                    SizedBox(height: 120),
                    Center(
                      child: Text(
                        'Aucun bien pour cette agence.\nLes biens se créent depuis REZI Web Pro.',
                        textAlign: TextAlign.center,
                        style: TextStyle(color: ReziTokens.textMuted),
                      ),
                    ),
                  ],
                )
              : ListView.builder(
                  padding: const EdgeInsets.fromLTRB(12, 12, 12, 100),
                  itemCount: biens.length,
                  itemBuilder: (context, i) {
                    final b = biens[i];
                    return Card(
                      clipBehavior: Clip.antiAlias,
                      child: ListTile(
                        minVerticalPadding: 12,
                        leading: ClipRRect(
                          borderRadius: BorderRadius.circular(ReziTokens.radiusSm),
                          child: SizedBox(
                            width: 56,
                            height: 56,
                            child: b.photos.isEmpty
                                ? Container(
                                    color: ReziTokens.surface2,
                                    child: const Icon(Icons.photo_camera_outlined, color: ReziTokens.textMuted),
                                  )
                                : CachedNetworkImage(imageUrl: b.photos.first, fit: BoxFit.cover),
                          ),
                        ),
                        title: Text(b.titre, maxLines: 1, overflow: TextOverflow.ellipsis),
                        subtitle: Text(
                          '${b.reference} · ${b.photos.length} photo${b.photos.length > 1 ? 's' : ''}',
                        ),
                        trailing: const Icon(Icons.chevron_right),
                        onTap: () async {
                          await Navigator.of(context)
                              .push(MaterialPageRoute(builder: (_) => PhotosBienScreen(bien: b)));
                          _recharger();
                        },
                      ),
                    );
                  },
                ),
        );
      },
    );
  }
}

/// Photos d'un bien : galerie et ajout depuis l'appareil photo ou la galerie du téléphone.
class PhotosBienScreen extends StatefulWidget {
  final BienPro bien;
  const PhotosBienScreen({super.key, required this.bien});

  @override
  State<PhotosBienScreen> createState() => _PhotosBienScreenState();
}

const pieces = [
  ('facade', 'Façade'),
  ('salon', 'Salon'),
  ('chambre', 'Chambre'),
  ('cuisine', 'Cuisine'),
  ('salle_eau', "Salle d'eau"),
  ('exterieur', 'Extérieur / jardin'),
  ('vue', 'Vue'),
];

class _PhotosBienScreenState extends State<PhotosBienScreen> {
  final _picker = ImagePicker();
  late List<String> _photos = List.of(widget.bien.photos);
  String? _piece;
  int _enCours = 0;
  int _total = 0;

  Future<void> _ajouter(ImageSource source) async {
    // Compression à la prise de vue : une photo de téléphone (5 à 10 Mo) passe sous 1 Mo,
    // ce qui compte sur une connexion mobile depuis le terrain.
    final fichiers = source == ImageSource.camera
        ? [await _picker.pickImage(source: source, maxWidth: 2048, imageQuality: 82)].whereType<XFile>().toList()
        : await _picker.pickMultiImage(maxWidth: 2048, imageQuality: 82);
    if (fichiers.isEmpty) return;
    setState(() {
      _total = fichiers.length;
      _enCours = 0;
    });
    final api = ApiService();
    var echecs = 0;
    String? erreur;
    for (final f in fichiers) {
      try {
        final Uint8List octets = await f.readAsBytes();
        await api.ajouterPhotoBien(widget.bien.id, octets, f.name.isEmpty ? 'photo.jpg' : f.name, piece: _piece);
      } catch (e) {
        echecs++;
        erreur = e.toString().replaceFirst('Exception: ', '');
      }
      if (mounted) setState(() => _enCours++);
    }
    // Relecture du bien : les photos affichées sont celles réellement enregistrées par le serveur.
    BienPro? relu;
    try {
      relu = await api.bienPro(widget.bien.id);
    } catch (_) {}
    if (!mounted) return;
    setState(() {
      if (relu != null) _photos = relu.photos;
      _total = 0;
    });
    final envoyees = fichiers.length - echecs;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          echecs == 0
              ? '$envoyees photo${envoyees > 1 ? 's' : ''} ajoutée${envoyees > 1 ? 's' : ''}'
              : '$envoyees envoyée(s), $echecs en échec : $erreur',
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final b = widget.bien;
    final occupe = _total > 0;
    return Scaffold(
      appBar: AppBar(title: Text(b.titre, maxLines: 1, overflow: TextOverflow.ellipsis)),
      body: Column(
        children: [
          if (occupe)
            LinearProgressIndicator(
              value: _enCours / _total,
              semanticsLabel: 'Envoi des photos',
              semanticsValue: '$_enCours sur $_total',
            ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
            child: Wrap(
              spacing: 8,
              runSpacing: 4,
              children: [
                for (final (code, libelle) in pieces)
                  ChoiceChip(
                    label: Text(libelle),
                    selected: _piece == code,
                    onSelected: occupe ? null : (v) => setState(() => _piece = v ? code : null),
                  ),
              ],
            ),
          ),
          Expanded(
            child: _photos.isEmpty
                ? const Center(
                    child: Text('Aucune photo pour le moment.', style: TextStyle(color: ReziTokens.textMuted)),
                  )
                : GridView.builder(
                    padding: const EdgeInsets.all(12),
                    gridDelegate: const SliverGridDelegateWithMaxCrossAxisExtent(
                      maxCrossAxisExtent: 220,
                      mainAxisSpacing: 8,
                      crossAxisSpacing: 8,
                    ),
                    itemCount: _photos.length,
                    itemBuilder: (_, i) => ClipRRect(
                      borderRadius: BorderRadius.circular(ReziTokens.radiusSm),
                      child: CachedNetworkImage(imageUrl: _photos[i], fit: BoxFit.cover),
                    ),
                  ),
          ),
          if (b.peutModifier)
            SafeArea(
              top: false,
              child: Padding(
                padding: const EdgeInsets.fromLTRB(16, 8, 16, 12),
                child: Row(
                  children: [
                    Expanded(
                      child: FilledButton.icon(
                        onPressed: occupe ? null : () => _ajouter(ImageSource.camera),
                        icon: const Icon(Icons.photo_camera),
                        label: const Text('Prendre une photo'),
                        style: FilledButton.styleFrom(minimumSize: const Size(0, 48)),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: occupe ? null : () => _ajouter(ImageSource.gallery),
                        icon: const Icon(Icons.photo_library_outlined),
                        label: const Text('Galerie'),
                        style: OutlinedButton.styleFrom(minimumSize: const Size(0, 48)),
                      ),
                    ),
                  ],
                ),
              ),
            ),
        ],
      ),
    );
  }
}
