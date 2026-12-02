# The deployer: a role with only the deployer policy, which ./bmu aws assumes for the rehearsal, so that every
# AccessDenied is the policy's. Only the administrator role that applies this configuration may assume it. Its name
# doesn't start with bmu-: the policy lets the deployer change bmu-* roles, and it mustn't be able to change its own.
# The rehearsal always runs the simulated CollectionSpace, whose private DNS name (Cloud Map) needs Route 53. That is
# the only use of Route 53, so it isn't in the policy Operations attaches: the rehearsal's role alone gets it, inline.
# Sessions last an hour at most (assumed from an SSO session: role chaining), as rtl-BmuQaDeployer's.

data "aws_iam_session_context" "admin" {
  arn = data.aws_caller_identity.current.arn
}

resource "aws_iam_role" "deployer" {
  name                 = "${local.name}-deployer"
  max_session_duration = 3600
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { AWS = data.aws_iam_session_context.admin.issuer_arn }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_policy" "part" {
  count  = length(var.policy_parts)
  name   = "${local.name}-deployer-${count.index + 1}"
  policy = var.policy_parts[count.index]
}

resource "aws_iam_role_policy_attachment" "part" {
  count      = length(var.policy_parts)
  role       = aws_iam_role.deployer.name
  policy_arn = aws_iam_policy.part[count.index].arn
}

resource "aws_iam_role_policy" "simulator_dns" {
  name   = "${local.name}-simulator-dns"
  role   = aws_iam_role.deployer.id
  policy = file("${path.module}/../../iam/bmu-simulator-dns-policy.json")
}

# The app roles' permissions boundary, made here as Operations makes it in UC Berkeley's account, under the name the
# deployer policy requires (rtl-Bmu<Env>RoleBoundary). The deployer can't change it: it may only set it on bmu-<env>-*
# roles, and has no permission on any managed policy.
resource "aws_iam_policy" "role_boundary" {
  name   = "rtl-Bmu${title(var.env_name)}RoleBoundary"
  policy = var.role_boundary_policy
}
