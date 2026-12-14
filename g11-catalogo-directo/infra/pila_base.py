"""Pila CDK reutilizable: API Gateway (HTTP API) + Lambda en Python + DynamoDB + tareas programadas.

Requisito de los bounties de pey: todo se despliega con AWS CDK, APIs con Lambda + API Gateway
en Python y DynamoDB para los datos.

La API key de pey y el secreto del webhook NO se ponen en el codigo ni en variables de entorno:
viven en SSM Parameter Store como SecureString y la Lambda los lee al arrancar.
    /<proyecto>/pey-api-key
    /<proyecto>/pey-webhook-secret
Si no existen, la app corre en modo demo (cobros simulados y marcados como tales).
"""

from pathlib import Path

from aws_cdk import CfnOutput, Duration, RemovalPolicy, Stack, Tags
from aws_cdk import aws_apigatewayv2 as apigw
from aws_cdk import aws_apigatewayv2_integrations as integ
from aws_cdk import aws_dynamodb as ddb
from aws_cdk import aws_events as events
from aws_cdk import aws_events_targets as targets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from constructs import Construct


class PilaProyecto(Stack):
    def __init__(
        self,
        scope: Construct,
        id_: str,
        *,
        proyecto: str,
        codigo: Path,
        variables: dict | None = None,
        tareas: dict | None = None,
        memoria_mb: int = 512,
        timeout_s: int = 29,
        **kwargs,
    ) -> None:
        super().__init__(scope, id_, **kwargs)
        Tags.of(self).add("proyecto", proyecto)
        Tags.of(self).add("hackaton", "pey-2026")

        tabla = ddb.Table(
            self,
            "Datos",
            partition_key=ddb.Attribute(name="pk", type=ddb.AttributeType.STRING),
            sort_key=ddb.Attribute(name="sk", type=ddb.AttributeType.STRING),
            billing_mode=ddb.BillingMode.PAY_PER_REQUEST,
            time_to_live_attribute="ttl",
            removal_policy=RemovalPolicy.DESTROY,
        )

        param_key = f"/{proyecto}/pey-api-key"
        param_wh = f"/{proyecto}/pey-webhook-secret"
        env = {
            "TABLE_NAME": tabla.table_name,
            "PEY_API_KEY_PARAM": param_key,
            "PEY_WEBHOOK_SECRET_PARAM": param_wh,
            "PROYECTO": proyecto,
        }
        env.update(variables or {})

        fn = lambda_.Function(
            self,
            "Api",
            runtime=lambda_.Runtime.PYTHON_3_13,
            architecture=lambda_.Architecture.ARM_64,
            handler="handler.handler",
            code=lambda_.Code.from_asset(
                str(codigo),
                exclude=["**/__pycache__", "**/*.pyc", "data", "data/**", "tests", "tests/**", ".env"],
            ),
            memory_size=memoria_mb,
            timeout=Duration.seconds(timeout_s),
            environment=env,
            log_group=logs.LogGroup(
                self,
                "Logs",
                retention=logs.RetentionDays.ONE_WEEK,
                removal_policy=RemovalPolicy.DESTROY,
            ),
        )
        tabla.grant_read_write_data(fn)
        fn.add_to_role_policy(
            iam.PolicyStatement(
                actions=["ssm:GetParameter"],
                resources=[
                    f"arn:aws:ssm:{self.region}:{self.account}:parameter{param_key}",
                    f"arn:aws:ssm:{self.region}:{self.account}:parameter{param_wh}",
                ],
            )
        )

        api = apigw.HttpApi(
            self,
            "Http",
            api_name=f"{proyecto}-api",
            default_integration=integ.HttpLambdaIntegration("Lambda", fn),
        )

        for nombre, horario in (tareas or {"sondear": "rate(1 minute)"}).items():
            regla = events.Rule(self, f"Tarea-{nombre}", schedule=events.Schedule.expression(horario))
            regla.add_target(targets.LambdaFunction(fn, event=events.RuleTargetInput.from_object({"tarea": nombre})))

        self.funcion = fn
        self.tabla = tabla
        self.api = api
        CfnOutput(self, "Url", value=api.api_endpoint, description="URL publica del proyecto")
        CfnOutput(self, "WebhookPey", value=f"{api.api_endpoint}/webhooks/pey", description="Configurar en el portal de pey")
        CfnOutput(self, "ParametroApiKey", value=param_key)
        CfnOutput(self, "ParametroWebhook", value=param_wh)
