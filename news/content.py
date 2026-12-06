import nh3


def sanitize_article_html(value):
    return nh3.clean(
        value,
        tags={'p', 'br', 'strong', 'b', 'em', 'i', 'u', 's', 'h2', 'h3', 'h4', 'blockquote',
              'ul', 'ol', 'li', 'a', 'img', 'figure', 'figcaption', 'hr', 'pre', 'code', 'span'},
        attributes={'a': {'href', 'title'}, 'img': {'src', 'alt', 'width', 'height'}, '*': {'dir'}},
        url_schemes={'http', 'https', 'mailto'},
    )
