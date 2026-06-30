import React, { useState } from 'react'
import AppLayout from '@cloudscape-design/components/app-layout'
import TopNavigation from '@cloudscape-design/components/top-navigation'
import SideNavigation from '@cloudscape-design/components/side-navigation'
import { ScanPage } from './pages/ScanPage'
import { TickerPage } from './pages/TickerPage'

type Page = 'scan' | 'ticker'

export default function App() {
  const [activePage, setActivePage] = useState<Page>('scan')
  const [navOpen, setNavOpen] = useState(true)

  return (
    <>
      <TopNavigation
        identity={{
          href: '#',
          title: 'Afsar Scanner',
          logo: { src: 'https://d1.awsstatic.com/logos/aws-logo-lockups/poweredbyaws/PB_AWS_logo_RGB_stacked.547f032d90171cdea4bd84f191acfd9a7f4d43aa.png', alt: 'Noor' },
        }}
        utilities={[
          {
            type: 'button',
            text: 'Scanner',
            onClick: () => setActivePage('scan'),
          },
          {
            type: 'button',
            text: 'Ticker Lookup',
            onClick: () => setActivePage('ticker'),
          },
        ]}
        i18nStrings={{ overflowMenuTriggerText: 'More', overflowMenuTitleText: 'All' }}
      />
      <AppLayout
        navigationOpen={navOpen}
        onNavigationChange={({ detail }) => setNavOpen(detail.open)}
        navigation={
          <SideNavigation
            activeHref={`#${activePage}`}
            header={{ text: 'Afsar Scanner', href: '#scan' }}
            items={[
              { type: 'link', text: 'Scan Universe', href: '#scan' },
              { type: 'link', text: 'Ticker Lookup', href: '#ticker' },
            ]}
            onFollow={e => {
              e.preventDefault()
              setActivePage(e.detail.href.replace('#', '') as Page)
            }}
          />
        }
        content={activePage === 'scan' ? <ScanPage /> : <TickerPage />}
        toolsHide
      />
    </>
  )
}
