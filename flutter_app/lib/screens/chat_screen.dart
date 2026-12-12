import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:web_socket_channel/web_socket_channel.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import '../models/extra_models.dart';
import '../services/api_service.dart';
import '../theme/rezi_theme.dart';

class ChatScreen extends StatefulWidget {
  final String conversationId;
  final String autreUtilisateur;
  const ChatScreen({super.key, required this.conversationId, required this.autreUtilisateur});

  @override
  State<ChatScreen> createState() => _ChatScreenState();
}

class _ChatScreenState extends State<ChatScreen> {
  final _api = ApiService();
  final _storage = const FlutterSecureStorage();
  final _controller = TextEditingController();
  final _scroll = ScrollController();
  List<ChatMessage> _messages = [];
  WebSocketChannel? _channel;
  bool _loading = true;
  String? _moi;

  @override
  void initState() {
    super.initState();
    _init();
  }

  Future<void> _init() async {
    try {
      final msgs = await _api.fetchMessages(widget.conversationId);
      setState(() { _messages = msgs; _loading = false; });
      final token = await _storage.read(key: 'jwt_token');
      _moi = await _api.userId;
      // Le WebSocket est ouvert au nom de l'UTILISATEUR (et non de la conversation).
      if (token != null && _moi != null) {
        final uri = _api.messagesWebSocketUrl(_moi!, token);
        _channel = WebSocketChannel.connect(uri);
        _channel!.stream.listen((event) {
          final data = jsonDecode(event);
          // Message retiré par son auteur (ici ou sur un autre appareil)
          if (data['type'] == 'message_supprime' && data['conversation_id'].toString() == widget.conversationId) {
            final k = _messages.indexWhere((m) => m.id == data['id'].toString());
            if (k >= 0 && mounted) setState(() => _messages[k] = _messageSupprime(_messages[k]));
            return;
          }
          // Seuls les messages de CETTE conversation (ignorer présence, saisie, pong…).
          if (data['type'] != 'message' || data['conversation_id'].toString() != widget.conversationId) return;
          if (!mounted) return;
          setState(() => _messages.add(ChatMessage.fromJson(data)));
        }, onError: (_) {});
      }
    } catch (e) {
      setState(() => _loading = false);
    }
  }

  ChatMessage _messageSupprime(ChatMessage m) =>
      ChatMessage(id: m.id, expediteurId: m.expediteurId, contenu: '🚫 Message supprimé', date: m.date, lu: m.lu);

  Future<void> _supprimer(int i) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Supprimer ce message pour tout le monde ?'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Garder')),
          TextButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Supprimer')),
        ],
      ),
    );
    if (ok != true) return;
    try {
      await _api.supprimerMessage(_messages[i].id);
      if (mounted) setState(() => _messages[i] = _messageSupprime(_messages[i]));
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.toString().replaceFirst('Exception: ', ''))));
    }
  }

  void _send() {
    final text = _controller.text.trim();
    if (text.isEmpty) return;
    _channel?.sink.add(jsonEncode({
      'type': 'message',
      'contenu': text,
      'conversation_id': int.parse(widget.conversationId),
    }));
    _controller.clear();
  }

  @override
  void dispose() {
    _channel?.sink.close();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(widget.autreUtilisateur)),
      body: Column(
        children: [
          Expanded(
            child: _loading
                ? const Center(child: CircularProgressIndicator())
                : ListView.builder(
                    controller: _scroll,
                    padding: const EdgeInsets.all(12),
                    itemCount: _messages.length,
                    itemBuilder: (context, i) {
                      final m = _messages[i];
                      final deMoi = m.expediteurId == _moi;
                      final supprime = m.contenu == '🚫 Message supprimé';
                      return Align(
                        alignment: deMoi ? Alignment.centerRight : Alignment.centerLeft,
                        child: GestureDetector(
                          // Appui long sur SON message : le retirer pour tout le monde
                          onLongPress: deMoi && !supprime ? () => _supprimer(i) : null,
                          child: Container(
                          margin: const EdgeInsets.symmetric(vertical: 4),
                          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                          decoration: BoxDecoration(
                            color: deMoi
                                ? Theme.of(context).colorScheme.primaryContainer
                                : Theme.of(context).colorScheme.surfaceContainerHighest,
                            borderRadius: BorderRadius.circular(ReziTokens.radiusMd),
                          ),
                          child: Text(m.contenu, style: supprime ? const TextStyle(fontStyle: FontStyle.italic) : null),
                        ),
                        ),
                      );
                    },
                  ),
          ),
          Padding(
            padding: const EdgeInsets.all(10),
            child: Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _controller,
                    decoration: const InputDecoration(hintText: 'Votre message...'),
                    onSubmitted: (_) => _send(),
                  ),
                ),
                const SizedBox(width: 8),
                IconButton.filled(onPressed: _send, icon: const Icon(Icons.send_rounded)),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
