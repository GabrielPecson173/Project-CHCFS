import { Badge, Button, Paper, Stack, Table, Text, Title } from '@mantine/core'
import { useState } from 'react'

import { CHANNEL_LABELS, LANGUAGE_LABELS } from '../../types/patient'
import {
  KIND_LABELS,
  SOURCE_LABELS,
  type MessageTemplate,
  type SettingsScope,
} from '../../types/notification'
import { TemplateModal } from './TemplateModal'

interface Props {
  scope: SettingsScope
  isSystemAdmin: boolean
  templates: MessageTemplate[]
}

export function TemplatesTable({ scope, isSystemAdmin, templates }: Props) {
  const [target, setTarget] = useState<MessageTemplate | null>(null)

  return (
    <Paper withBorder p="md">
      <Stack>
        <Title order={4}>Message templates</Title>
        <Table.ScrollContainer minWidth={700}>
          <Table verticalSpacing="sm">
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Message</Table.Th>
                <Table.Th>Channel</Table.Th>
                <Table.Th>Language</Table.Th>
                <Table.Th>Preview</Table.Th>
                <Table.Th>Source</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {templates.map((template) => (
                <Table.Tr key={`${template.kind}-${template.channel}-${template.language}`}>
                  <Table.Td>{KIND_LABELS[template.kind]}</Table.Td>
                  <Table.Td>{CHANNEL_LABELS[template.channel]}</Table.Td>
                  <Table.Td>{LANGUAGE_LABELS[template.language]}</Table.Td>
                  <Table.Td maw={320}>
                    <Text lineClamp={2} size="sm">
                      {template.subject || template.body}
                    </Text>
                  </Table.Td>
                  <Table.Td>
                    <Badge color={template.source === 'default' ? 'gray' : 'blue'} variant="light">
                      {SOURCE_LABELS[template.source]}
                    </Badge>
                  </Table.Td>
                  <Table.Td ta="right">
                    <Button onClick={() => setTarget(template)} size="compact-sm" variant="default">
                      Edit
                    </Button>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      </Stack>

      {target && (
        <TemplateModal
          isSystemAdmin={isSystemAdmin}
          onClose={() => setTarget(null)}
          scope={scope}
          template={target}
        />
      )}
    </Paper>
  )
}
