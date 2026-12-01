import { useEffect } from "react";
import { Alert, Box, Button, Typography } from "@mui/material";
import { Link } from "react-router-dom";

import { PageContainer } from "../../components/layout/PageContainer";

export function ExaLaunchPage({ href }: { href?: string }) {
  useEffect(() => {
    if (href) window.location.replace(href);
  }, [href]);

  return (
    <PageContainer>
      <Box component="main" sx={{ p: "var(--page-gutter)" }}>
        <Typography component="h1" variant="h1" gutterBottom>Exaで資格勉強</Typography>
        {href ? (
          <Button href={href} rel="noreferrer" variant="contained">Exaを開く</Button>
        ) : (
          <Alert severity="warning">Exaの接続先を確認してください。CalibooとExaには別々のホスト名が必要です。</Alert>
        )}
        <Button component={Link} to="/home">ホームに戻る</Button>
      </Box>
    </PageContainer>
  );
}
