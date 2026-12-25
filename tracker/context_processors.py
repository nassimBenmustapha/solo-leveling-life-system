from .translations import TRANSLATIONS, get_translations


def language_context(request):
    lang = request.session.get('lang', 'en')
    if lang not in TRANSLATIONS:
        lang = 'en'
    return {
        'current_lang': lang,
        't': get_translations(lang),
        'available_langs': [(code, data['lang_name']) for code, data in TRANSLATIONS.items()],
    }
