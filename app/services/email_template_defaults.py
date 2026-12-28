"""Default branded HTML email templates for onboarding invites."""

from app.domain.email_templates import (
    TEMPLATE_ADMINISTRATOR_INVITE,
    TEMPLATE_CARETAKER_INVITE,
    TEMPLATE_CLIENT_ACTIVATION,
    TEMPLATE_PASSWORD_RESET,
    TEMPLATE_CLIENT_WELCOME,
    TEMPLATE_COMMITTEE_INVITE,
    TEMPLATE_INVITATION_REMINDER,
    TEMPLATE_PLATFORM_INVITE,
    TEMPLATE_PLATFORM_INVITE_MULTIFAMILY,
    TEMPLATE_PROPERTY_MANAGER_INVITE,
    TEMPLATE_BUILDING_MEMBER_INVITE,
    TEMPLATE_RESIDENT_INVITE,
    TEMPLATE_MANAGEMENT_TASK_ASSIGNED,
    TEMPLATE_MANAGEMENT_TASK_STATUS_CHANGED,
    TEMPLATE_MANAGEMENT_TASK_COMPLETION_REVIEW,
    TEMPLATE_PROJECT_CREATED,
    TEMPLATE_TOPIC_ASSIGN_READY,
    TEMPLATE_TOPIC_NO_CONSENSUS,
    TEMPLATE_TOPIC_CREATED,
    TEMPLATE_TOPIC_PARTICIPANT_ADDED,
    TEMPLATE_TOPIC_DELETED,
    TEMPLATE_TOPIC_OPINION,
    TEMPLATE_TOPIC_MENTION,
    TEMPLATE_TOPIC_RESULTADO_VOTE,
    TEMPLATE_TOPIC_STATUS_CHANGED,
)


def _shell(
    *,
    title: str,
    inner: str,
    logo_alt: str = "TuComité",
    tagline: str = "Tu comunidad, mejor conectada",
    team_label: str = "Equipo TuComité",
    footer_note: str = "Este mensaje fue enviado por TuComité. Si no esperabas este correo, puedes ignorarlo.",
) -> str:
    """Wrap body content in a professional TuComité email chrome with logo."""
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{title}</title>
</head>
<body style="margin:0;padding:0;background:#f3f5f8;font-family:Arial,Helvetica,sans-serif;color:#1b2430;">
  <!-- email-shell-v3 -->
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f3f5f8;padding:32px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:600px;background:#ffffff;border:1px solid #e2e8f0;">
          <tr>
            <td style="height:4px;background:#0f2d6b;font-size:0;line-height:0;">&nbsp;</td>
          </tr>
          <tr>
            <td style="padding:28px 36px 18px;border-bottom:1px solid #e8edf3;">
              <img src="{{{{logo_url}}}}" alt="{logo_alt}" width="200" style="display:block;max-width:200px;height:auto;border:0;" />
              <div style="margin-top:10px;font-size:12px;letter-spacing:0.08em;text-transform:uppercase;color:#64748b;">{tagline}</div>
            </td>
          </tr>
          <tr>
            <td style="padding:32px 36px 12px;font-family:Arial,Helvetica,sans-serif;color:#1b2430;">
              {inner}
            </td>
          </tr>
          <tr>
            <td style="padding:20px 36px 28px;border-top:1px solid #e8edf3;background:#f8fafc;">
              <p style="margin:0 0 4px;font-size:13px;line-height:1.5;color:#1b2430;"><strong>{team_label}</strong></p>
              <p style="margin:0 0 10px;font-size:13px;line-height:1.45;"><a href="{{{{site_url}}}}" style="color:#0f2d6b;text-decoration:none;">tucomite.cl</a></p>
              <p style="margin:0;font-size:12px;line-height:1.45;color:#64748b;">{footer_note}</p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def _register_cta() -> str:
    """Primary CTA that opens the public /register?token=… link."""
    return """
              <p style="margin:24px 0 12px;">
                <a href="{{invite_url}}" style="display:inline-block;padding:12px 22px;background:#0f2d6b;color:#ffffff;font-size:15px;font-weight:700;text-decoration:none;">Regístrate</a>
              </p>
              <p style="margin:0 0 18px;font-size:13px;line-height:1.55;color:#64748b;">Si el botón no funciona, abre este enlace:<br />
              <a href="{{invite_url}}" style="color:#0f2d6b;word-break:break-all;">{{invite_url}}</a></p>
"""


DEFAULT_TEMPLATES: dict[str, dict[str, str]] = {
    TEMPLATE_PLATFORM_INVITE: {
        "name": "Invitación plataforma",
        "subject": "¡Bienvenido a TuComité! Tu comunidad comienza una nueva etapa",
        "html_body": _shell(
            title="Invitación plataforma",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">Bienvenido a TuComité</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Nos alegra que tu comunidad sea parte de esta nueva forma de organizar, comunicar y gestionar las decisiones de su edificio.</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Sabemos que liderar un comité implica tiempo, compromiso y muchas conversaciones. Por eso creamos <strong>TuComité.cl</strong>, una plataforma diseñada para ayudarte a transformar esas conversaciones en decisiones claras, organizadas y con seguimiento.</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;"><strong>Como presidente del comité, serás quien dé el primer paso.</strong></p>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;"><strong>Para comenzar:</strong></p>
              <p style="margin:22px 0;text-align:center;">
                <a href="{{invite_url}}" style="display:inline-block;padding:14px 28px;background:#0f2d6b;color:#ffffff;font-size:16px;font-weight:700;text-decoration:none;">Regístrate</a>
              </p>
              <ul style="margin:0 0 18px;padding-left:20px;font-size:15px;line-height:1.65;">
                <li>Invita a los demás integrantes del comité.</li>
                <li>Incorpora al administrador y al mayordomo, si corresponde.</li>
                <li>Crea el primer tema que quieran gestionar como comunidad.</li>
              </ul>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;"><strong>¿Qué podrán hacer desde ahora?</strong></p>
              <ul style="margin:0 0 18px;padding-left:20px;font-size:15px;line-height:1.65;">
                <li>Organizar los temas importantes del edificio.</li>
                <li>Participar en votaciones y registrar decisiones.</li>
                <li>Consultar los acuerdos y su historial.</li>
                <li>Dar seguimiento al avance de los asuntos del comité.</li>
              </ul>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;"><strong>Tu opinión también construye TuComité.</strong></p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Estás participando en nuestras primeras experiencias con comunidades reales. Queremos escucharte, acompañarte y mejorar la herramienta junto a ustedes.</p>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;">¿Necesitas ayuda para comenzar?</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Solicita una video llamada con nuestro equipo para guiarte y acompañarte:<br />
              <a href="mailto:hola@tucomite.cl" style="color:#0f2d6b;">hola@tucomite.cl</a><br />
              +56 9 5801 6449</p>
              <p style="margin:0;font-size:15px;line-height:1.6;"><strong>Bienvenido a una gestión más simple, conectada y organizada.</strong></p>
            """,
        ),
    },
    TEMPLATE_PLATFORM_INVITE_MULTIFAMILY: {
        "name": "Invitación multifamily (Owner)",
        "subject": "¡Bienvenido a TuComité Multifamily! Empieza a ordenar la operación de tu edificio",
        "html_body": _shell(
            title="Invitación multifamily",
            logo_alt="TuComité Multifamily",
            tagline="Para edificios multifamily",
            team_label="Equipo TuComité Multifamily",
            footer_note="Edificios multifamily mejor conectados.",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">Bienvenido a TuComité Multifamily</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Nos alegra que tu edificio forme parte de esta nueva forma de organizar, decidir y dar seguimiento a la operación de un multifamily con un solo propietario.</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">En un edificio 100% en arriendo no vota un comité: <strong>decide el Owner</strong> y ejecuta el Property Manager. Por eso <strong>TuComité Multifamily</strong> ordena el mismo flujo —abrir, decidir, dejar constancia y ver que se cumpla— con un solo aprobador.</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;"><strong>Como Owner, serás quien dé el primer paso.</strong></p>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;"><strong>Para comenzar:</strong></p>
              <p style="margin:22px 0;text-align:center;">
                <a href="{{invite_url}}" style="display:inline-block;padding:14px 28px;background:#0f2d6b;color:#ffffff;font-size:16px;font-weight:700;text-decoration:none;">Regístrate</a>
              </p>
              <p style="margin:0 0 18px;font-size:14px;line-height:1.55;color:#5a6a8a;text-align:center;">Si el botón no funciona, abre este enlace:<br />
              <a href="{{invite_url}}" style="color:#0f2d6b;word-break:break-all;">{{invite_url}}</a></p>
              <ul style="margin:0 0 18px;padding-left:20px;font-size:15px;line-height:1.65;">
                <li>Completa el alta de tu edificio.</li>
                <li>Más adelante podrás incorporar al Property Manager y al Landing Team.</li>
                <li>Usa Inicio para empezar a operar con trazabilidad.</li>
              </ul>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;"><strong>¿Qué ganas con la plataforma?</strong></p>
              <ul style="margin:0 0 18px;padding-left:20px;font-size:15px;line-height:1.65;">
                <li>Aprobaciones del propietario con fecha, comentario y adjuntos.</li>
                <li>Decisiones fuera del correo y del WhatsApp, con responsable y seguimiento.</li>
                <li>Un lugar donde se cruzan operación, acuerdos y resultados.</li>
                <li>Control y trazabilidad sin cambiar tu forma de decidir caso a caso.</li>
              </ul>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;"><strong>Tu opinión también construye TuComité Multifamily.</strong></p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Estás participando en nuestras primeras experiencias con edificios reales. Queremos escucharte, acompañarte y mejorar la herramienta junto a ustedes.</p>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;">¿Necesitas ayuda para comenzar?</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Solicita una video llamada con nuestro equipo para guiarte y acompañarte:<br />
              <a href="mailto:hola@tucomite.cl" style="color:#0f2d6b;">hola@tucomite.cl</a><br />
              +56 9 5801 6449</p>
              <p style="margin:0;font-size:15px;line-height:1.6;"><strong>Bienvenido a una operación más simple, conectada y con seguimiento.</strong></p>
            """,
        ),
    },
    TEMPLATE_PROPERTY_MANAGER_INVITE: {
        "name": "Invitación Property Manager",
        "subject": "¡Bienvenido a TuComité Multifamily! Te invitaron como Property Manager",
        "html_body": _shell(
            title="Invitación Property Manager",
            logo_alt="TuComité Multifamily",
            tagline="Para edificios multifamily",
            team_label="Equipo TuComité Multifamily",
            footer_note="Edificios multifamily mejor conectados.",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">¡Bienvenido a TuComité Multifamily!</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">El Owner de <strong>{{building_name}}</strong> te invitó a operar el edificio como <strong>Property Manager</strong>.</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">En un multifamily 100% en arriendo no vota un comité: <strong>decide el Owner</strong> y <strong>tú ejecutas</strong>. TuComité Multifamily ordena el mismo flujo —abrir, decidir, dejar constancia y ver que se cumpla— para que cargues datos, informes y cierres sin retrabajo en correo o Excel.</p>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;"><strong>¿Qué podrás hacer como Property Manager?</strong></p>
              <ul style="margin:0 0 18px;padding-left:20px;font-size:15px;line-height:1.65;">
                <li>Cargar datos de unidades, contratos, renovaciones y rotaciones.</li>
                <li>Ejecutar lo que el Owner aprueba (precios, gastos, términos) y dejar constancia.</li>
                <li>Informar avances, cerrar temas y registrar postventas o reacondicionamientos.</li>
                <li>Seguir cobranza, renovaciones y reuniones con plazos e historial.</li>
                <li>Recibir avisos cuando algo vence (actas, cartas, compromisos) sin chasear a mano.</li>
              </ul>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;"><strong>Para comenzar:</strong></p>
"""
            + _register_cta()
            + """
              <ol style="margin:0 0 18px;padding-left:20px;font-size:15px;line-height:1.65;">
                <li>Toca <strong>Regístrate</strong> y crea tu contraseña.</li>
                <li>Entra al panel de <strong>{{building_name}}</strong> como Property Manager.</li>
                <li>Revisa lo pendiente de ejecutar y comienza a cargar o cerrar según el flujo del Owner.</li>
              </ol>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;"><strong>Menos retrabajo. Más seguimiento. El Owner decide; tú ejecutas.</strong></p>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;">¿Necesitas ayuda para comenzar?</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Escríbenos:<br />
              <a href="mailto:hola@tucomite.cl" style="color:#0f2d6b;">hola@tucomite.cl</a><br />
              +56 9 5801 6449</p>
              <p style="margin:0;font-size:15px;line-height:1.6;"><strong>Bienvenido a una operación más simple, conectada y con seguimiento.</strong></p>
            """,
        ),
    },
    TEMPLATE_BUILDING_MEMBER_INVITE: {
        "name": "Invitación a un rol del edificio",
        "subject": "Te invitaron a {{building_name}} en TuComité Multifamily",
        "html_body": _shell(
            title="Invitación al edificio",
            logo_alt="TuComité Multifamily",
            tagline="Para edificios multifamily",
            team_label="Equipo TuComité Multifamily",
            footer_note="Edificios multifamily mejor conectados.",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">Te invitaron a {{building_name}}</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Te dieron acceso al panel de <strong>{{building_name}}</strong> en TuComité Multifamily para seguir los temas del edificio con plazos e historial.</p>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;"><strong>Para comenzar:</strong></p>
"""
            + _register_cta()
            + """
              <ol style="margin:0 0 18px;padding-left:20px;font-size:15px;line-height:1.65;">
                <li>Toca <strong>Regístrate</strong> y crea tu contraseña.</li>
                <li>Entra al panel de <strong>{{building_name}}</strong>.</li>
              </ol>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;">¿Necesitas ayuda? Escríbenos a
              <a href="mailto:hola@tucomite.cl" style="color:#0f2d6b;">hola@tucomite.cl</a>.</p>
            """,
        ),
    },
    TEMPLATE_CLIENT_ACTIVATION: {
        "name": "Activación de cuenta",
        "subject": "Activa tu cuenta en TuComité",
        "html_body": _shell(
            title="Activación de cuenta",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">¡Bienvenido a TuComité!</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Recibimos el registro de <strong>{{building_name}}</strong>. Para comenzar, activá tu cuenta con el botón de abajo.</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Correo de acceso: <strong>{{email}}</strong></p>
              <p style="margin:28px 0;text-align:center;">
                <a href="{{invite_url}}" style="display:inline-block;padding:14px 28px;background:#0f2d6b;color:#ffffff;font-size:16px;font-weight:700;text-decoration:none;">Activar cuenta</a>
              </p>
              <p style="margin:0 0 14px;font-size:14px;line-height:1.55;color:#5a6a8a;">Si el botón no funciona, abre este enlace:<br />
              <a href="{{invite_url}}" style="color:#0f2d6b;word-break:break-all;">{{invite_url}}</a></p>
              <p style="margin:0;font-size:15px;line-height:1.6;">Después de activar, vas a ingresar al panel de TuComité.</p>
            """,
        ),
    },

    TEMPLATE_PASSWORD_RESET: {
        "name": "Recuperación de contraseña",
        "subject": "Restablece tu contraseña en TuComité",
        "html_body": _shell(
            title="Recuperación de contraseña",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">Recuperar acceso</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Recibimos una solicitud para restablecer la contraseña de <strong>{{email}}</strong>.</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">El enlace es de un solo uso y caduca en una hora.</p>
              <p style="margin:28px 0;text-align:center;">
                <a href="{{invite_url}}" style="display:inline-block;padding:14px 28px;background:#0f2d6b;color:#ffffff;font-size:16px;font-weight:700;text-decoration:none;">Crear nueva contraseña</a>
              </p>
              <p style="margin:0 0 14px;font-size:14px;line-height:1.55;color:#5a6a8a;">Si el botón no funciona, abre este enlace:<br />
              <a href="{{invite_url}}" style="color:#0f2d6b;word-break:break-all;">{{invite_url}}</a></p>
              <p style="margin:0;font-size:15px;line-height:1.6;">Si no pediste este cambio, puedes ignorar este correo.</p>
            """,
        ),
    },
    TEMPLATE_CLIENT_WELCOME: {
        "name": "Bienvenida cliente",
        "subject": "¡Bienvenido a TuComité! Tu comunidad comienza una nueva etapa",
        "html_body": _shell(
            title="Bienvenida cliente",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">¡Bienvenido a TuComité!</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Nos alegra que tu comunidad sea parte de esta nueva forma de organizar, comunicar y gestionar las decisiones de su edificio.</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Sabemos que liderar un comité implica tiempo, compromiso y muchas conversaciones. Por eso creamos <strong>TuComité.cl</strong>, una plataforma diseñada para ayudarte a transformar esas conversaciones en decisiones claras, organizadas y con seguimiento.</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;"><strong>Como presidente del comité, serás quien dé el primer paso.</strong></p>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;"><strong>Tus datos de acceso:</strong></p>
              <ul style="margin:0 0 18px;padding-left:20px;font-size:15px;line-height:1.65;">
                <li>Correo: <strong>{{email}}</strong></li>
                <li>Clave temporal: <strong>{{password}}</strong></li>
              </ul>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;"><strong>Para comenzar:</strong></p>
              <ol style="margin:0 0 18px;padding-left:20px;font-size:15px;line-height:1.65;">
                <li>Ingresa a <a href="{{invite_url}}" style="color:#0f2d6b;">TuComité</a> con el correo y la clave de arriba.</li>
                <li>Configura el perfil de tu edificio.</li>
                <li>Invita a los demás integrantes del comité: en configuración, usuarios y el botón +Agregar.</li>
                <li>Incorpora al administrador y al mayordomo, si corresponde.</li>
                <li>Crea el primer tema que quieran gestionar como comunidad.</li>
              </ol>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;"><strong>¿Qué podrán hacer desde ahora?</strong></p>
              <ul style="margin:0 0 18px;padding-left:20px;font-size:15px;line-height:1.65;">
                <li>Organizar los temas importantes del edificio.</li>
                <li>Participar en votaciones y registrar decisiones.</li>
                <li>Consultar los acuerdos y su historial.</li>
                <li>Dar seguimiento al avance de los asuntos del comité.</li>
              </ul>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;"><strong>Tu opinión también construye TuComité.</strong></p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Estás participando en nuestras primeras experiencias con comunidades reales. Queremos escucharte, acompañarte y mejorar la herramienta junto a ustedes.</p>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;">¿Necesitas ayuda para comenzar?</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Solicita una video llamada con nuestro equipo:<br />
              <a href="mailto:hola@tucomite.cl" style="color:#0f2d6b;">hola@tucomite.cl</a><br />
              +56 9 5801 6449</p>
              <p style="margin:0;font-size:15px;line-height:1.6;"><strong>Bienvenido a una gestión más simple, conectada y organizada.</strong></p>
            """,
        ),
    },
    TEMPLATE_COMMITTEE_INVITE: {
        "name": "Invitación comité",
        "subject": "¡Tu comunidad tiene una nueva forma de trabajar en equipo!",
        "html_body": _shell(
            title="Invitación comité",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">¡Tu comunidad tiene una nueva forma de trabajar en equipo!</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Has sido invitado a formar parte del espacio digital de <strong>{{building_name}}</strong> en TuComité.cl.</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Una plataforma creada para que los integrantes del comité puedan comunicarse mejor, organizar los temas importantes y tomar decisiones de manera más clara y ordenada.</p>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;"><strong>¿Qué podrás hacer en TuComité?</strong></p>
              <ul style="margin:0 0 18px;padding-left:20px;font-size:15px;line-height:1.65;">
                <li>Conocer los temas que están siendo tratados.</li>
                <li>Compartir tus opiniones y comentarios.</li>
                <li>Participar en las votaciones del comité.</li>
                <li>Revisar acuerdos y decisiones anteriores.</li>
                <li>Consultar el estado de los asuntos en desarrollo.</li>
              </ul>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;"><strong>¿Cómo comenzar?</strong></p>
"""
            + _register_cta()
            + """
              <ol style="margin:0 0 18px;padding-left:20px;font-size:15px;line-height:1.65;">
                <li>Toca <strong>Regístrate</strong> y crea tu contraseña.</li>
                <li>Explorá los temas de tu edificio.</li>
                <li>¡Comenzá a participar!</li>
              </ol>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;"><strong>Menos mensajes perdidos. Más decisiones claras.</strong></p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Estamos comenzando esta experiencia con comunidades reales, por lo que tus sugerencias serán muy valiosas para seguir mejorando.</p>
              <p style="margin:0;font-size:15px;line-height:1.6;">¿Tienes dudas? Escríbenos:<br />
              <a href="mailto:hola@tucomite.cl" style="color:#0f2d6b;">hola@tucomite.cl</a><br />
              +56 9 5801 6449</p>
            """,
        ),
    },
    TEMPLATE_ADMINISTRATOR_INVITE: {
        "name": "Invitación administrador",
        "subject": "¡Bienvenido a TuComité!",
        "html_body": _shell(
            title="Invitación administrador",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">¡Bienvenido a TuComité!</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">El comité de <strong>{{building_name}}</strong> te ha invitado a participar en su nuevo espacio de gestión digital.</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Sabemos que una buena administración necesita comunicación clara, coordinación y seguimiento. Por eso desarrollamos TuComité, una herramienta que facilita el trabajo conjunto entre la administración y el comité.</p>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;"><strong>¿Qué buscamos mejorar?</strong></p>
              <ul style="margin:0 0 18px;padding-left:20px;font-size:15px;line-height:1.65;">
                <li>Centralizar los asuntos relevantes de la comunidad.</li>
                <li>Facilitar la comunicación con el comité.</li>
                <li>Mantener un registro organizado de decisiones y acuerdos.</li>
                <li>Mejorar el seguimiento de los temas pendientes.</li>
                <li>Reducir la pérdida de información entre mensajes y conversaciones.</li>
              </ul>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;"><strong>Para comenzar:</strong></p>
"""
            + _register_cta()
            + """
              <ol style="margin:0 0 18px;padding-left:20px;font-size:15px;line-height:1.65;">
                <li>Toca <strong>Regístrate</strong> y crea tu cuenta de administrador.</li>
                <li>Revisa la información disponible de tu comunidad.</li>
                <li>Comenzá a colaborar con el comité según los permisos habilitados.</li>
              </ol>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;"><strong>Una comunidad mejor organizada también facilita tu trabajo.</strong></p>
              <p style="margin:0;font-size:15px;line-height:1.6;">Si tienes dudas o sugerencias, estaremos encantados de ayudarte.<br />
              <a href="mailto:hola@tucomite.cl" style="color:#0f2d6b;">hola@tucomite.cl</a><br />
              +56 9 5801 6449</p>
            """,
        ),
    },
    TEMPLATE_CARETAKER_INVITE: {
        "name": "Invitación mayordomo",
        "subject": "¡Te damos la bienvenida a TuComité!",
        "html_body": _shell(
            title="Invitación mayordomo",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">¡Te damos la bienvenida a TuComité!</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">El comité de <strong>{{building_name}}</strong> te ha invitado a participar en una nueva herramienta que busca facilitar la comunicación y organización de nuestra comunidad.</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Sabemos que tu trabajo es fundamental para el funcionamiento diario del edificio. Por eso queremos que también formes parte de este espacio.</p>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;"><strong>¿Para qué te servirá TuComité?</strong></p>
              <ul style="margin:0 0 18px;padding-left:20px;font-size:15px;line-height:1.65;">
                <li>Conocer los asuntos del edificio que requieran tu participación.</li>
                <li>Mantener una comunicación más organizada.</li>
                <li>Consultar la información compartida contigo.</li>
                <li>Apoyar el seguimiento de las actividades que te correspondan.</li>
              </ul>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;"><strong>Comenzar es muy sencillo:</strong></p>
"""
            + _register_cta()
            + """
              <ol style="margin:0 0 18px;padding-left:20px;font-size:15px;line-height:1.65;">
                <li>Toca <strong>Regístrate</strong> y crea tu contraseña.</li>
                <li>Revisa la información disponible para tu perfil.</li>
              </ol>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Nuestro objetivo es facilitar el trabajo de todos, evitando confusiones y mejorando la coordinación.</p>
              <p style="margin:0;font-size:15px;line-height:1.6;">Si tienes dudas o sugerencias, estaremos encantados de ayudarte.<br />
              <a href="mailto:hola@tucomite.cl" style="color:#0f2d6b;">hola@tucomite.cl</a><br />
              +56 9 5801 6449</p>
            """,
        ),
    },
    TEMPLATE_RESIDENT_INVITE: {
        "name": "Invitación residente",
        "subject": "¡Tenemos novedades para tu comunidad!",
        "html_body": _shell(
            title="Invitación residente",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">¡Tenemos novedades para tu comunidad!</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">En <strong>{{building_name}}</strong> estamos comenzando a utilizar TuComité.cl, una plataforma digital creada para mejorar la organización y la comunicación entre quienes trabajan por el bienestar de nuestro edificio.</p>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;"><strong>¿Qué es TuComité?</strong></p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Es una herramienta que ayuda al comité y a la administración a organizar los temas importantes, gestionar decisiones y mantener un mejor seguimiento de los acuerdos.</p>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;"><strong>¿Qué significa esto para ti?</strong></p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Una comunidad que puede trabajar de manera más organizada, con mejor comunicación y mayor claridad sobre los asuntos que se gestionan.</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">TuComité está creciendo y, progresivamente, incorporaremos nuevas funciones y beneficios pensados también para los residentes.</p>
              <p style="margin:0 0 8px;font-size:15px;line-height:1.6;"><strong>Para unirte al edificio:</strong></p>
"""
            + _register_cta()
            + """
              <p style="margin:0;font-size:15px;line-height:1.6;">Estamos construyendo una mejor experiencia para vivir en comunidad.<br />¡Bienvenido a esta nueva etapa!</p>
            """,
        ),
    },
    TEMPLATE_PROJECT_CREATED: {
        "name": "Iniciativa creada",
        "subject": "Nueva iniciativa en {{building_name}}: {{project_title}}",
        "html_body": _shell(
            title="Iniciativa creada",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">Se creó una nueva iniciativa</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;"><strong>{{actor_name}}</strong> registró una iniciativa en <strong>{{building_name}}</strong>.</p>
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 18px;border:1px solid #e2e8f0;background:#f8fafc;">
                <tr>
                  <td style="padding:16px 18px;">
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Iniciativa</p>
                    <p style="margin:0 0 12px;font-size:17px;line-height:1.4;font-weight:700;color:#001545;">{{project_title}}</p>
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Fecha límite</p>
                    <p style="margin:0 0 12px;font-size:15px;line-height:1.5;color:#001545;">{{project_due_date}}</p>
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Detalle</p>
                    <p style="margin:0;font-size:15px;line-height:1.6;color:#001545;">{{project_description}}</p>
                  </td>
                </tr>
              </table>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Abre Iniciativas para revisar el detalle y hacer seguimiento.</p>
              <p style="margin:22px 0 10px;text-align:center;">
                <a href="{{project_url}}" style="display:inline-block;padding:14px 28px;background:#0f2d6b;color:#ffffff;font-size:16px;font-weight:700;text-decoration:none;">Ver iniciativas</a>
              </p>
              <p style="margin:0;font-size:14px;line-height:1.55;color:#5a6a8a;text-align:center;">Si el botón no funciona, abre este enlace:<br />
              <a href="{{project_url}}" style="color:#0f2d6b;word-break:break-all;">{{project_url}}</a></p>
            """,
        ),
    },
    TEMPLATE_TOPIC_CREATED: {
        "name": "Tema creado",
        "subject": "Nuevo tema en {{building_name}}: {{topic_title}}",
        "html_body": _shell(
            title="Tema creado",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">Se creó un nuevo tema</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;"><strong>{{actor_name}}</strong> abrió un tema en <strong>{{building_name}}</strong>.</p>
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 18px;border:1px solid #e2e8f0;background:#f8fafc;">
                <tr>
                  <td style="padding:16px 18px;">
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Tema</p>
                    <p style="margin:0 0 12px;font-size:17px;line-height:1.4;font-weight:700;color:#001545;">{{topic_title}}</p>
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Columna</p>
                    <p style="margin:0 0 12px;font-size:15px;line-height:1.5;color:#001545;">{{topic_status}}</p>
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Detalle</p>
                    <p style="margin:0;font-size:15px;line-height:1.6;color:#001545;">{{topic_description}}</p>
                  </td>
                </tr>
              </table>
              <p style="margin:22px 0 10px;text-align:center;">
                <a href="{{topic_url}}" style="display:inline-block;padding:14px 28px;background:#0f2d6b;color:#ffffff;font-size:16px;font-weight:700;text-decoration:none;">Ver temas</a>
              </p>
              <p style="margin:0;font-size:14px;line-height:1.55;color:#5a6a8a;text-align:center;">Si el botón no funciona, abre este enlace:<br />
              <a href="{{topic_url}}" style="color:#0f2d6b;word-break:break-all;">{{topic_url}}</a></p>
            """,
        ),
    },
    TEMPLATE_TOPIC_PARTICIPANT_ADDED: {
        "name": "Te agregaron a un tema",
        "subject": "{{building_name}}: te agregaron al tema «{{topic_title}}»",
        "html_body": _shell(
            title="Te agregaron a un tema",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">Te agregaron a un tema</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;"><strong>{{actor_name}}</strong> te incluyó como persona relacionada en un tema de <strong>{{building_name}}</strong>.</p>
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 18px;border:1px solid #e2e8f0;background:#f8fafc;">
                <tr>
                  <td style="padding:16px 18px;">
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Tema</p>
                    <p style="margin:0 0 12px;font-size:17px;line-height:1.4;font-weight:700;color:#001545;">{{topic_title}}</p>
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Columna</p>
                    <p style="margin:0 0 12px;font-size:15px;line-height:1.5;color:#001545;">{{topic_status}}</p>
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Detalle</p>
                    <p style="margin:0;font-size:15px;line-height:1.6;color:#001545;">{{topic_description}}</p>
                  </td>
                </tr>
              </table>
              <p style="margin:22px 0 10px;text-align:center;">
                <a href="{{topic_url}}" style="display:inline-block;padding:14px 28px;background:#0f2d6b;color:#ffffff;font-size:16px;font-weight:700;text-decoration:none;">Ver temas</a>
              </p>
              <p style="margin:0;font-size:14px;line-height:1.55;color:#5a6a8a;text-align:center;">Si el botón no funciona, abre este enlace:<br />
              <a href="{{topic_url}}" style="color:#0f2d6b;word-break:break-all;">{{topic_url}}</a></p>
            """,
        ),
    },
    TEMPLATE_TOPIC_STATUS_CHANGED: {
        "name": "Tema cambió de columna",
        "subject": "{{building_name}}: «{{topic_title}}» pasó a {{topic_status}}",
        "html_body": _shell(
            title="Tema cambió de columna",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">Un tema cambió de columna</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;"><strong>{{actor_name}}</strong> actualizó el estado de un tema en <strong>{{building_name}}</strong>.</p>
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 18px;border:1px solid #e2e8f0;background:#f8fafc;">
                <tr>
                  <td style="padding:16px 18px;">
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Tema</p>
                    <p style="margin:0 0 12px;font-size:17px;line-height:1.4;font-weight:700;color:#001545;">{{topic_title}}</p>
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Antes</p>
                    <p style="margin:0 0 12px;font-size:15px;line-height:1.5;color:#001545;">{{previous_status}}</p>
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Ahora</p>
                    <p style="margin:0;font-size:15px;line-height:1.5;font-weight:700;color:#001545;">{{topic_status}}</p>
                  </td>
                </tr>
              </table>
              <p style="margin:22px 0 10px;text-align:center;">
                <a href="{{topic_url}}" style="display:inline-block;padding:14px 28px;background:#0f2d6b;color:#ffffff;font-size:16px;font-weight:700;text-decoration:none;">Ver temas</a>
              </p>
              <p style="margin:0;font-size:14px;line-height:1.55;color:#5a6a8a;text-align:center;">Si el botón no funciona, abre este enlace:<br />
              <a href="{{topic_url}}" style="color:#0f2d6b;word-break:break-all;">{{topic_url}}</a></p>
            """,
        ),
    },
    TEMPLATE_TOPIC_RESULTADO_VOTE: {
        "name": "Resultado No del tema",
        "subject": "{{building_name}}: Resultado No en «{{topic_title}}»",
        "html_body": _shell(
            title="Resultado: no cumple",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">El Resultado indica que no cumple</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;"><strong>{{actor_name}}</strong> votó que el trabajo no cumple en <strong>{{building_name}}</strong>.</p>
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 18px;border:1px solid #e2e8f0;background:#f8fafc;">
                <tr>
                  <td style="padding:16px 18px;">
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Tema</p>
                    <p style="margin:0 0 12px;font-size:17px;line-height:1.4;font-weight:700;color:#001545;">{{topic_title}}</p>
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">¿Se resolvió?</p>
                    <p style="margin:0 0 12px;font-size:15px;line-height:1.5;font-weight:700;color:#001545;">{{topic_status}}</p>
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Detalle</p>
                    <p style="margin:0;font-size:15px;line-height:1.6;color:#001545;">{{topic_description}}</p>
                  </td>
                </tr>
              </table>
              <p style="margin:22px 0 10px;text-align:center;">
                <a href="{{topic_url}}" style="display:inline-block;padding:14px 28px;background:#0f2d6b;color:#ffffff;font-size:16px;font-weight:700;text-decoration:none;">Ver temas</a>
              </p>
            """,
        ),
    },
    TEMPLATE_TOPIC_DELETED: {
        "name": "Tema eliminado",
        "subject": "{{building_name}}: se eliminó «{{topic_title}}»",
        "html_body": _shell(
            title="Tema eliminado",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">Un tema fue eliminado</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;"><strong>{{actor_name}}</strong> eliminó un tema en <strong>{{building_name}}</strong>.</p>
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 18px;border:1px solid #e2e8f0;background:#f8fafc;">
                <tr>
                  <td style="padding:16px 18px;">
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Tema</p>
                    <p style="margin:0 0 12px;font-size:17px;line-height:1.4;font-weight:700;color:#001545;">{{topic_title}}</p>
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Detalle</p>
                    <p style="margin:0;font-size:15px;line-height:1.6;color:#001545;">{{topic_description}}</p>
                  </td>
                </tr>
              </table>
              <p style="margin:22px 0 10px;text-align:center;">
                <a href="{{topic_url}}" style="display:inline-block;padding:14px 28px;background:#0f2d6b;color:#ffffff;font-size:16px;font-weight:700;text-decoration:none;">Ver temas</a>
              </p>
            """,
        ),
    },
    TEMPLATE_TOPIC_OPINION: {
        "name": "Se inició el debate en un tema",
        "subject": "{{building_name}}: se inició el debate de «{{topic_title}}»",
        "html_body": _shell(
            title="Se inició el debate",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">Se inició el debate</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;"><strong>{{actor_name}}</strong> escribió la primera opinión y abrió el debate en un tema de <strong>{{building_name}}</strong>.</p>
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 18px;border:1px solid #e2e8f0;background:#f8fafc;">
                <tr>
                  <td style="padding:16px 18px;">
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Tema</p>
                    <p style="margin:0 0 12px;font-size:17px;line-height:1.4;font-weight:700;color:#001545;">{{topic_title}}</p>
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Detalle</p>
                    <p style="margin:0;font-size:15px;line-height:1.6;color:#001545;">{{topic_description}}</p>
                  </td>
                </tr>
              </table>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Abre el tema y entra a Opiniones para participar en la conversación.</p>
              <p style="margin:22px 0 10px;text-align:center;">
                <a href="{{topic_url}}" style="display:inline-block;padding:14px 28px;background:#0f2d6b;color:#ffffff;font-size:16px;font-weight:700;text-decoration:none;">Ver opiniones</a>
              </p>
              <p style="margin:0;font-size:14px;line-height:1.55;color:#5a6a8a;text-align:center;">Si el botón no funciona, abre este enlace:<br />
              <a href="{{topic_url}}" style="color:#0f2d6b;word-break:break-all;">{{topic_url}}</a></p>
            """,
        ),
    },
    TEMPLATE_TOPIC_ASSIGN_READY: {
        "name": "Tema listo para asignar",
        "subject": "{{building_name}}: «{{topic_title}}» ya tiene los votos para asignar",
        "html_body": _shell(
            title="Tema listo para asignar",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">La votación terminó con la mayoría necesaria</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">El tema de <strong>{{building_name}}</strong> reunió el 50% o más de votos. Cualquier miembro del comité puede asignar a la persona responsable de ejecutarlo.</p>
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 18px;border:1px solid #e2e8f0;background:#f8fafc;">
                <tr>
                  <td style="padding:16px 18px;">
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Tema</p>
                    <p style="margin:0 0 12px;font-size:17px;line-height:1.4;font-weight:700;color:#001545;">{{topic_title}}</p>
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Detalle</p>
                    <p style="margin:0;font-size:15px;line-height:1.6;color:#001545;">{{topic_description}}</p>
                  </td>
                </tr>
              </table>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Ingresa a Temas, abre la tarjeta en <strong>{{topic_status}}</strong> y elige <strong>Asignar ejecución</strong> para definir al responsable y las fechas.</p>
              <p style="margin:22px 0 10px;text-align:center;">
                <a href="{{topic_url}}" style="display:inline-block;padding:14px 28px;background:#0f2d6b;color:#ffffff;font-size:16px;font-weight:700;text-decoration:none;">Asignar ahora</a>
              </p>
              <p style="margin:0;font-size:14px;line-height:1.55;color:#5a6a8a;text-align:center;">Si el botón no funciona, abre este enlace:<br />
              <a href="{{topic_url}}" style="color:#0f2d6b;word-break:break-all;">{{topic_url}}</a></p>
            """,
        ),
    },
    TEMPLATE_TOPIC_NO_CONSENSUS: {
        "name": "Tema sin consenso",
        "subject": "{{building_name}}: «{{topic_title}}» quedó sin consenso",
        "html_body": _shell(
            title="Tema sin consenso",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">Todavía no hay consenso en este tema</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">La votación de <strong>{{building_name}}</strong> cerró sin la mayoría necesaria. El tema permanece en <strong>Esperando decisión</strong> mientras conversan con respeto.</p>
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 18px;border:1px solid #e2e8f0;background:#f8fafc;">
                <tr>
                  <td style="padding:16px 18px;">
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Tema</p>
                    <p style="margin:0 0 12px;font-size:17px;line-height:1.4;font-weight:700;color:#001545;">{{topic_title}}</p>
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Qué decidir</p>
                    <p style="margin:0;font-size:15px;line-height:1.6;color:#001545;">{{topic_description}}</p>
                  </td>
                </tr>
              </table>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Te invitamos a abrir el tema y continuar el diálogo en <strong>Opiniones</strong>, con un tono profesional y respetuoso. Usen el <strong>plazo de consenso</strong> configurado en el edificio para acercar posiciones y, si hace falta, actualizar su voto.</p>
              <p style="margin:22px 0 10px;text-align:center;">
                <a href="{{topic_url}}" style="display:inline-block;padding:14px 28px;background:#0f2d6b;color:#ffffff;font-size:16px;font-weight:700;text-decoration:none;">Abrir Opiniones</a>
              </p>
              <p style="margin:0;font-size:14px;line-height:1.55;color:#5a6a8a;text-align:center;">Si el botón no funciona, abre este enlace:<br />
              <a href="{{topic_url}}" style="color:#0f2d6b;word-break:break-all;">{{topic_url}}</a></p>
            """,
        ),
    },
    TEMPLATE_MANAGEMENT_TASK_ASSIGNED: {
        "name": "Tarea de Gestión asignada",
        "subject": "Nueva tarea en Gestión: {{topic_title}}",
        "html_body": _shell(
            title="Tarea de Gestión asignada",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">Te asignaron una tarea para ejecutar</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;"><strong>{{actor_name}}</strong> te dejó una tarea en Gestión de <strong>{{building_name}}</strong>.</p>
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 18px;border:1px solid #e2e8f0;background:#f8fafc;">
                <tr>
                  <td style="padding:16px 18px;">
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Tarea</p>
                    <p style="margin:0 0 12px;font-size:17px;line-height:1.4;font-weight:700;color:#001545;">{{topic_title}}</p>
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Detalle</p>
                    <p style="margin:0;font-size:15px;line-height:1.6;color:#001545;">{{topic_description}}</p>
                  </td>
                </tr>
              </table>
              <p style="margin:22px 0 10px;text-align:center;">
                <a href="{{topic_url}}" style="display:inline-block;padding:14px 28px;background:#0f2d6b;color:#ffffff;font-size:16px;font-weight:700;text-decoration:none;">Abrir Gestión</a>
              </p>
              <p style="margin:0;font-size:14px;line-height:1.55;color:#5a6a8a;text-align:center;">Si el botón no funciona, abre este enlace:<br />
              <a href="{{topic_url}}" style="color:#0f2d6b;word-break:break-all;">{{topic_url}}</a></p>
            """,
        ),
    },
    TEMPLATE_MANAGEMENT_TASK_STATUS_CHANGED: {
        "name": "Cambio de estado en Gestión",
        "subject": "Actualización de tarea: {{topic_title}}",
        "html_body": _shell(
            title="Cambio de estado en Gestión",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">Hubo un avance en una tarea de Gestión</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;"><strong>{{actor_name}}</strong> actualizó el estado de una tarea en <strong>{{building_name}}</strong>.</p>
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 18px;border:1px solid #e2e8f0;background:#f8fafc;">
                <tr>
                  <td style="padding:16px 18px;">
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Tarea</p>
                    <p style="margin:0 0 12px;font-size:17px;line-height:1.4;font-weight:700;color:#001545;">{{topic_title}}</p>
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Detalle</p>
                    <p style="margin:0;font-size:15px;line-height:1.6;color:#001545;">{{topic_description}}</p>
                  </td>
                </tr>
              </table>
              <p style="margin:22px 0 10px;text-align:center;">
                <a href="{{topic_url}}" style="display:inline-block;padding:14px 28px;background:#0f2d6b;color:#ffffff;font-size:16px;font-weight:700;text-decoration:none;">Ver temas</a>
              </p>
              <p style="margin:0;font-size:14px;line-height:1.55;color:#5a6a8a;text-align:center;">Si el botón no funciona, abre este enlace:<br />
              <a href="{{topic_url}}" style="color:#0f2d6b;word-break:break-all;">{{topic_url}}</a></p>
            """,
        ),
    },
    TEMPLATE_MANAGEMENT_TASK_COMPLETION_REVIEW: {
        "name": "Resultado de Gestión para revisar",
        "subject": "Trabajo culminado: revisa {{topic_title}}",
        "html_body": _shell(
            title="Resultado listo para tu revisión",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#001545;">El administrador informó el resultado</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;"><strong>{{actor_name}}</strong> registró lo realizado en <strong>{{building_name}}</strong>. Revisa la evidencia y confirma si se culmina la tarea.</p>
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 18px;border:1px solid #e2e8f0;background:#f8fafc;">
                <tr>
                  <td style="padding:16px 18px;">
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Tarea</p>
                    <p style="margin:0 0 12px;font-size:17px;line-height:1.4;font-weight:700;color:#001545;">{{topic_title}}</p>
                    <p style="margin:0 0 8px;font-size:13px;letter-spacing:0.04em;color:#5a6a8a;text-transform:uppercase;">Resultado</p>
                    <p style="margin:0;font-size:15px;line-height:1.6;color:#001545;">{{topic_description}}</p>
                  </td>
                </tr>
              </table>
              <p style="margin:22px 0 10px;text-align:center;">
                <a href="{{topic_url}}" style="display:inline-block;padding:14px 28px;background:#0f2d6b;color:#ffffff;font-size:16px;font-weight:700;text-decoration:none;">Revisar en Temas</a>
              </p>
              <p style="margin:0;font-size:14px;line-height:1.55;color:#5a6a8a;text-align:center;">Si el botón no funciona, abre este enlace:<br />
              <a href="{{topic_url}}" style="color:#0f2d6b;word-break:break-all;">{{topic_url}}</a></p>
            """,
        ),
    },
    TEMPLATE_INVITATION_REMINDER: {
        "name": "Recordatorio de invitación",
        "subject": "{{building_name}}: tu invitación a TuComité sigue pendiente",
        "html_body": _shell(
            title="Recordatorio de invitación",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#0f2d6b;">Tu invitación sigue pendiente</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Te escribimos para recordarte que la invitación a <strong>{{building_name}}</strong> todavía no ha sido aceptada. No se te olvide completar el registro: el comité te está esperando para que puedas revisar los temas, opinar y votar.</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Si aún no has ingresado, puedes usar el mismo enlace de la invitación. Toma solo unos minutos.</p>
"""
            + _register_cta()
            + """
              <p style="margin:0;font-size:15px;line-height:1.6;">Si ya aceptaste la invitación, puedes ignorar este recordatorio.</p>
            """,
        ),
    },
    TEMPLATE_TOPIC_MENTION: {
        "name": "Te mencionaron en un tema",
        "subject": "{{building_name}}: {{actor_name}} te mencionó en «{{topic_title}}»",
        "html_body": _shell(
            title="Te mencionaron en un tema",
            inner="""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola, {{name}}:</p>
              <p style="margin:0 0 14px;font-size:20px;line-height:1.35;font-weight:700;color:#0f2d6b;">Solicitaron tu opinión</p>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;"><strong>{{actor_name}}</strong> te mencionó en una opinión del tema <strong>{{topic_title}}</strong>, en <strong>{{building_name}}</strong>. Tu comentario puede ayudar a avanzar la conversación.</p>
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 18px;border:1px solid #e2e8f0;background:#f8fafc;">
                <tr>
                  <td style="padding:16px 18px;">
                    <p style="margin:0 0 8px;font-size:12px;letter-spacing:0.06em;color:#64748b;text-transform:uppercase;">Tema</p>
                    <p style="margin:0 0 12px;font-size:17px;line-height:1.4;font-weight:700;color:#0f2d6b;">{{topic_title}}</p>
                    <p style="margin:0 0 8px;font-size:12px;letter-spacing:0.06em;color:#64748b;text-transform:uppercase;">Opinión</p>
                    <p style="margin:0;font-size:15px;line-height:1.6;color:#1b2430;">{{opinion_body}}</p>
                  </td>
                </tr>
              </table>
              <p style="margin:0 0 14px;font-size:15px;line-height:1.6;">Abre el tema y entra a Opiniones para responder.</p>
              <p style="margin:24px 0 12px;">
                <a href="{{topic_url}}" style="display:inline-block;padding:12px 22px;background:#0f2d6b;color:#ffffff;font-size:15px;font-weight:700;text-decoration:none;">Ver opiniones</a>
              </p>
              <p style="margin:0;font-size:13px;line-height:1.55;color:#64748b;">Si el botón no funciona, abre este enlace:<br />
              <a href="{{topic_url}}" style="color:#0f2d6b;word-break:break-all;">{{topic_url}}</a></p>
            """,
        ),
    },
}
