"""Shared WeasyPrint styles and helpers for motion/inquiry PDF exports."""


def use_gruene_ci_for_parties(parties):
    """Green CI when every supporting party is Die Grünen and the set is non-empty."""
    party_list = list(parties)
    if not party_list:
        return False
    return all(party.is_gruene for party in party_list)


def gruene_footer_label(parties):
    """Footer line: party name and district for green-branded PDFs."""
    party_list = list(parties)
    if not party_list:
        return ''
    party = party_list[0]
    if party.district:
        return f'{party.name} – {party.district.name}'
    return party.name


GRUENE_CI_CSS = '''
@page {
    size: A4;
    margin: 12.6mm;
    @bottom-center {
        content: element(pdf-footer);
        vertical-align: top;
    }
}
.gruene-pdf-footer {
    position: running(pdf-footer);
    width: 100%;
    font-size: 9pt;
    color: #257639;
    border-top: 2px solid #56af31;
    padding-top: 4px;
    text-align: center;
}
.gruene-pdf-footer .page-number::before {
    content: counter(page);
}
body.gruene-ci {
    font-family: Tahoma, "Liberation Sans", Arial, sans-serif;
    margin: 0;
    line-height: 1.3;
    font-size: 11pt;
    color: #1a1a1a;
}
body.gruene-ci p { line-height: 1.3; margin: 0 0 0.75em 0; }
body.gruene-ci h1 {
    font-size: 18pt;
    font-weight: bold;
    line-height: 1.05;
    color: #257639;
    margin: 0 0 0.5em 0;
    text-align: left;
}
body.gruene-ci h2 {
    font-size: 14pt;
    font-weight: bold;
    color: #257639;
    text-align: left;
    margin: 1.25em 0 0.35em 0;
    padding-bottom: 4px;
    border-bottom: 3px solid #56af31;
}
body.gruene-ci .gruene-top-bar {
    height: 6mm;
    background-color: #257639;
    margin: -12.6mm -12.6mm 8mm -12.6mm;
    width: calc(100% + 25.2mm);
}
body.gruene-ci .gruene-header-logos {
    margin-bottom: 12px;
}
body.gruene-ci .gruene-header-logos img {
    max-height: 16mm;
    max-width: 45mm;
    margin-right: 8px;
    vertical-align: middle;
}
body.gruene-ci .gruene-header-logos .party-name-fallback {
    font-size: 14pt;
    font-weight: bold;
    color: #257639;
}
body.gruene-ci .header { text-align: left; margin-bottom: 16px; }
body.gruene-ci .title-accent {
    width: 48px;
    height: 5px;
    background-color: #ffed00;
    margin: 8px 0 12px 0;
}
body.gruene-ci .stoerer {
    display: inline-block;
    background-color: #e6007e;
    color: #fff;
    padding: 6px 14px;
    font-size: 12pt;
    font-weight: bold;
    transform: rotate(-5deg);
    margin-bottom: 12px;
}
body.gruene-ci .meta-table { width: 100%; border-collapse: collapse; margin: 12px 0; }
body.gruene-ci .meta-table th,
body.gruene-ci .meta-table td {
    border: 1px solid #ddd;
    padding: 8px;
    text-align: left;
}
body.gruene-ci .meta-table th {
    background-color: #257639;
    color: #fff;
    font-weight: bold;
}
body.gruene-ci .timeline-entry {
    margin-bottom: 10px;
    padding: 8px;
    border-left: 3px solid #56af31;
    padding-left: 12px;
}
body.gruene-ci .section { margin-bottom: 20px; }
body.gruene-ci .motion-intro { margin-bottom: 16px; }
body.gruene-ci .file-number { margin-top: 8px; color: #333; }
'''

MOTION_NEUTRAL_CSS = '''
    body { font-family: Arial, sans-serif; margin: 20px; line-height: 1.6; }
    p { line-height: 1.6; }
    h1 { font-size: 20px; }
    h2 { font-size: 16px; text-align: center; }
    .header { text-align: center; margin-bottom: 30px; }
    .motion-info { margin-bottom: 30px; }
    .motion-text { margin-bottom: 20px; }
    .votes-table { width: 100%; border-collapse: collapse; margin-top: 20px; }
    .votes-table th, .votes-table td { border: 1px solid #ddd; padding: 8px; text-align: left; }
    .votes-table th { background-color: #f2f2f2; }
    .vote-badge { padding: 4px 8px; border-radius: 4px; font-size: 12px; }
    .vote-yes { background-color: #28a745; color: white; }
    .vote-no { background-color: #dc3545; color: white; }
    .vote-abstain { background-color: #ffc107; color: black; }
    .vote-absent { background-color: #6c757d; color: white; }
    .comments-section { margin-top: 20px; }
    .comment { margin-bottom: 15px; padding: 10px; border: 1px solid #ddd; background-color: #f9f9f9; }
    .attachments-section { margin-top: 20px; }
    .attachment { margin-bottom: 10px; padding: 8px; border: 1px solid #ddd; }
'''

INQUIRY_NEUTRAL_CSS = '''
    body { font-family: Arial, sans-serif; margin: 20px; line-height: 1.6; }
    p { line-height: 1.6; }
    h1 { font-size: 20px; }
    h2 { font-size: 16px; }
    .header { text-align: center; margin-bottom: 20px; }
    .section { margin-bottom: 20px; }
    .meta-table { width: 100%; border-collapse: collapse; margin: 12px 0; }
    .meta-table th, .meta-table td { border: 1px solid #ddd; padding: 8px; text-align: left; }
    .meta-table th { background-color: #f2f2f2; }
    .attachments-section { margin-top: 16px; }
    .timeline-entry { margin-bottom: 10px; padding: 8px; border-left: 3px solid #ccc; padding-left: 12px; }
'''